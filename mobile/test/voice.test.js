import { test } from 'node:test'
import assert from 'node:assert/strict'
import { BLOCK_S, classify, countClaps, decide, suggestThreshold, understood } from '../src/lib/claps.js'
import { createSpeech } from '../src/lib/speech.js'
import { createVoiceListener } from '../src/lib/voice.js'
import { ATTEMPT_FAILED, RETRY_WORD, retryClaps } from '../src/lib/lines.js'

// Synthetic 16 kHz audio: a quiet room with short loud bursts (claps) at the given seconds,
// turned into the loudness numbers the phone sends.
const RATE = 16000
const BLOCK = 372
function audio(seconds, claps = [], { noise = 40, loud = 20000, clapS = 0.04 } = {}) {
  let seed = 1
  const random = () => ((seed = (seed * 48271) % 2147483647) / 2147483647) * 2 - 1
  const pcm = Int16Array.from({ length: seconds * RATE }, (_, i) => {
    const t = i / RATE
    return random() * (claps.some((c) => t >= c && t < c + clapS) ? loud : noise)
  })
  const energies = []
  for (let i = 0; i + BLOCK <= pcm.length; i += BLOCK) {
    energies.push(pcm.subarray(i, i + BLOCK).reduce((a, s) => a + Math.abs(s), 0) / BLOCK)
  }
  return energies
}

test('claps are counted over the calibrated room noise', () => {
  const threshold = suggestThreshold(audio(1))
  assert.equal(threshold, 700)
  assert.equal(countClaps(audio(5), threshold), 0)
  assert.equal(countClaps(audio(5, [1]), threshold), 1)
  assert.equal(countClaps(audio(5, [1, 1.6]), threshold), 2)
  assert.equal(countClaps(audio(5, [0.5, 1.2, 1.9]), threshold), 3)
  assert.equal(countClaps(audio(5, [1, 1.12]), threshold), 1, 'an echo is the same clap')
  assert.ok(Math.abs(BLOCK_S - BLOCK / RATE) < 1e-9)
})

test('a noisy room raises the threshold, within limits', () => {
  const threshold = suggestThreshold(audio(1, [], { noise: 600 }))
  assert.ok(threshold >= 900 && threshold < 1500, String(threshold))
  assert.equal(countClaps(audio(5, [1, 2], { noise: 600 }), threshold), 2)
  assert.equal(suggestThreshold([9000]), 3000)
  assert.equal(suggestThreshold([]), 700)
})

test('a tap while the room is measured does not hide later claps', () => {
  // the first try on a real phone: mostly quiet, a few very loud values
  const room = [...Array(36).fill(55), 1560, 1274, 1177, 1055, 864, 700, 300]
  const threshold = suggestThreshold(room)
  assert.equal(threshold, 700)
  const claps = [...Array(20).fill(55), 2400, 1500, 900, ...Array(30).fill(55), 2100, 1400, 800, ...Array(20).fill(55)]
  assert.equal(countClaps(claps, threshold), 2)
  const speech = [...Array(20).fill(55), 437, 410, 352, 626, 487, 460, ...Array(20).fill(55)]
  assert.equal(countClaps(speech, threshold), 0)
})

test('words and the clap map are the engine’s', () => {
  assert.equal(classify('the police'), 'danger')
  assert.equal(classify('smoke'), 'fire')
  assert.equal(classify('help'), 'health')
  assert.equal(classify('banana'), null)
  assert.ok(understood(''))
  assert.ok(understood('uh the'))
  assert.ok(!understood('banana'))
  assert.deepEqual(decide('', 2), { category: 'health', word: null, named: false })
  assert.deepEqual(decide('', 3), { category: 'fire', word: null, named: false })
  assert.deepEqual(decide('', 4), { category: 'danger', word: null, named: false })
  assert.deepEqual(decide('', 6), { category: null, word: null, named: false })
  assert.deepEqual(decide('there is a fire at ours', 2), { category: 'fire', word: 'fire', named: true })
  assert.deepEqual(decide('help', 2), { category: 'health', word: 'help', named: false })
})

// A scripted microphone: each recording takes the next entry. When the script ends, the listener stops.
function run(script, { during = {}, blocked = () => false } = {}) {
  const said = []
  const alerts = []
  const captures = []
  const speech = createSpeech({
    speak: async (text) => {
      said.push(text)
    },
    stop: () => {},
  })
  return new Promise((resolve) => {
    let listener
    const ears = {
      open: async () => {},
      close: async () => {},
      capture: async ({ ms, recognise }) => {
        const n = captures.length
        captures.push({ ms, recognise })
        during[n]?.(speech)
        if (n >= script.length) {
          listener.stop()
          resolve({ said, alerts, captures })
          return { energies: [], text: '' }
        }
        const s = script[n]
        return { energies: s.claps ? audio(5, s.claps) : audio(1), text: s.text ?? '' }
      },
    }
    listener = createVoiceListener({
      ears,
      speech,
      blocked,
      onAlert: (a) => alerts.push(a),
      onStatus: () => {},
      timers: { setTimeout: (fn) => setImmediate(fn), clearTimeout: () => {} },
    })
    listener.start()
  })
}
const room = {}
const help = { text: 'help me' }
const two = { claps: [1, 1.6] }
const one = { claps: [1] }

test('word, claps, service word', async () => {
  const r = await run([room, help, two, { text: 'fire' }])
  assert.deepEqual(r.alerts, [{ clapCount: 2, category: 'fire', word: 'fire', named: true }])
  assert.deepEqual(r.captures.slice(0, 4), [
    { ms: 1000, recognise: false },
    { ms: 4500, recognise: true },
    { ms: 5000, recognise: false },
    { ms: 4500, recognise: true },
  ])
})

test('silence after the claps: the clap map chooses', async () => {
  const r = await run([room, help, { claps: [0.5, 1.2, 1.9] }, room])
  assert.deepEqual(r.alerts, [{ clapCount: 3, category: 'fire', word: null, named: false }])
})

test('claps without the word, or the word without claps, do nothing', async () => {
  assert.deepEqual((await run([room, two, { text: 'fire' }])).alerts, [])
  assert.deepEqual((await run([room, help])).alerts, [])
})

test('one more go at the claps, then HELP is offered', async () => {
  const again = await run([room, help, one, two, room])
  assert.ok(again.said.includes(retryClaps(1, 2)))
  assert.equal(again.alerts.length, 1)

  const failed = await run([room, help, one, room])
  assert.ok(failed.said.includes(retryClaps(1, 2)))
  assert.equal(failed.said.at(-1), ATTEMPT_FAILED)
  assert.deepEqual(failed.alerts, [])
})

test('a word that is not understood uses up the one retry', async () => {
  const r = await run([room, help, two, { text: 'banana' }, two, { text: 'banana' }])
  assert.ok(r.said.includes(RETRY_WORD))
  assert.equal(r.said.at(-1), ATTEMPT_FAILED)
  assert.deepEqual(r.alerts, [])
})

test('the phone never obeys its own voice', async () => {
  const line = (speech) => speech.say('Help is coming.')
  assert.deepEqual((await run([room, help, two, room], { during: { 1: line } })).alerts, [])
  assert.deepEqual((await run([room, help, two, room], { during: { 2: line } })).alerts, [])
  assert.deepEqual((await run([room, help, two, room], { during: { 3: line } })).alerts, [])
})

test('a button countdown in the middle drops the attempt', async () => {
  let counting = false
  const r = await run([room, help, two, room], {
    blocked: () => counting,
    during: {
      2: () => {
        counting = true
        setImmediate(() => setImmediate(() => (counting = false)))
      },
    },
  })
  assert.deepEqual(r.alerts, [])
})

test('speech: a cut-off line does not leave the app deaf', async () => {
  let ended
  const speech = createSpeech({ speak: () => new Promise((r) => (ended = r)), stop: () => {} })
  speech.say('one')
  speech.say('two') // "one" never reports an end
  assert.ok(speech.speaking())
  const waited = speech.wait()
  ended()
  await waited
  assert.ok(!speech.speaking())
  speech.say('three')
  speech.hush()
  assert.ok(!speech.speaking())
})
