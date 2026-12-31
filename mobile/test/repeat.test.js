// "HELP three times" (the setting): counting, its own voice, and that claps still work.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { countHelps, decideRepeat, keywordHeard } from '../src/lib/claps.js'
import { createSpeech } from '../src/lib/speech.js'
import { createVoiceListener } from '../src/lib/voice.js'
import { REPEAT_HEARD, keywordLine, keywordLineRepeat } from '../src/lib/lines.js'

const quiet = Array(200).fill(55)
const claps = [...Array(20).fill(55), 2400, 1500, 900, ...Array(30).fill(55), 2100, 1400, 800, ...Array(20).fill(55)]

// A scripted microphone: each recording takes the next entry and `step` ms of the clock.
function run(script, { helpThrice = true, step = 4500, during = {}, blocked = () => false } = {}) {
  const said = []
  const alerts = []
  const captures = []
  let clock = 0
  const speech = createSpeech({ speak: async (text) => void said.push(text), stop: () => {} })
  return new Promise((resolve) => {
    let listener
    const ears = {
      open: async () => {},
      close: async () => {},
      capture: async (options) => {
        const n = captures.length
        captures.push(options)
        clock += step
        during[n]?.(speech)
        if (n >= script.length) {
          listener.stop()
          resolve({ said, alerts, captures })
          return { energies: [], text: '' }
        }
        return { energies: quiet, text: '', listed: '', guesses: [], ...script[n] }
      },
    }
    listener = createVoiceListener({
      ears,
      speech,
      blocked,
      helpThrice,
      now: () => clock,
      onAlert: (a) => alerts.push(a),
      onStatus: () => {},
      timers: { setTimeout: (fn) => setImmediate(fn), clearTimeout: () => {} },
    })
    listener.start()
  })
}
const room = {}
const help = { text: 'help' }
const thrice = { text: 'help help help' }
const all = { clapCount: 0, category: null, word: null, named: false }

test('helps are counted by the single keyword’s rule', () => {
  assert.equal(countHelps('help help help'), 3)
  assert.equal(countHelps('hell hell hell', 'help help help'), 3)
  assert.equal(countHelps('hell hell hell', '[unk] help'), 1)
  assert.equal(countHelps('help hell', 'help help'), 2)
  assert.equal(countHelps('hello held health shelf', 'help help help'), 0)
  assert.ok(!keywordHeard('hell', '[unk]'))
})

test('after three, only a word that names a service chooses one', () => {
  for (const said of ['', 'help', 'help me', 'emergency', 'banana']) assert.equal(decideRepeat(said).category, null, said)
  assert.deepEqual(decideRepeat('help police'), { category: 'danger', word: 'police', named: true })
})

test('three in one utterance: no claps, all services', async () => {
  const r = await run([room, thrice, room])
  assert.deepEqual(r.alerts, [all])
  assert.equal(r.said[0], REPEAT_HEARD)
  assert.equal((await run([room, thrice, { text: 'fire' }])).alerts[0].category, 'fire')
})

test('counted across the HELP recording and the clap recording', async () => {
  const r = await run([room, help, { text: 'help help' }, room])
  assert.deepEqual(r.alerts, [all])
  assert.equal(r.said[0], keywordLineRepeat(2))
  assert.deepEqual(r.captures[2].grammar, ['help', '[unk]'])
  assert.deepEqual((await run([room, help, help, help, room])).alerts, [all], 'and across the retry')
})

test('two, or three too far apart, are not enough', async () => {
  assert.deepEqual((await run([room, help, help, room, room])).alerts, [])
  assert.deepEqual((await run([room, help, help, help, room], { step: 9000 })).alerts, [])
})

test('off: as before, and the clap recording is not read for words', async () => {
  const r = await run([room, thrice, thrice, room, room], { helpThrice: false })
  assert.deepEqual(r.alerts, [])
  assert.equal(r.said[0], keywordLine(2))
  assert.equal(r.captures[2].grammar, undefined)
})

test('keyword then claps still works with it on', async () => {
  const r = await run([room, help, { energies: claps }, { text: 'police' }])
  assert.deepEqual(r.alerts, [{ clapCount: 2, category: 'danger', word: 'police', named: true }])
})

test('a recording the phone spoke into is not counted', async () => {
  const line = (speech) => speech.say('Help is on the way.')
  assert.deepEqual((await run([room, help, { text: 'help help' }, room], { during: { 2: line } })).alerts, [])
  assert.deepEqual((await run([room, thrice, room], { during: { 1: line } })).alerts, [])
})

test('the service recording being lost does not lose the alert; a countdown does end it', async () => {
  const line = (speech) => speech.say('Battery low.')
  assert.deepEqual((await run([room, thrice, { text: 'fire' }], { during: { 2: line } })).alerts, [all])
  let counting = false
  const r = await run([room, thrice, room], {
    blocked: () => counting,
    during: {
      2: () => {
        counting = true
        setImmediate(() => (counting = false))
      },
    },
  })
  assert.deepEqual(r.alerts, [])
})
