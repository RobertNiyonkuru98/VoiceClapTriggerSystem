// Hands-free: the trigger word, then claps, then an optional word, as in mteas/listener.py and
// mteas/emergency_system.py. It only starts the engine's cancellable countdown; it sends nothing.
//   ears:    { open(), capture({ ms, recognise, grammar, alternatives }) -> { energies, text, listed, guesses }, close() }  (EarsPlugin)
//   speech:  createSpeech() - our own voice; a recording it spoke into is thrown away
//   blocked: () => true while a countdown runs or Quiet is on
//   onStatus(state, line): 'starting' | 'ready' | 'claps' | 'word' | 'failed' | 'error'
//   onReading({ claps?, keyword? }): what the last recording measured, for testing on a phone
import {
  ALTERNATIVES,
  CALIBRATE_MS,
  CLAP_MS,
  CLAPS_NEEDED,
  KEYWORD_GRAMMAR,
  KEYWORD_MS,
  QUIET_WINDOWS,
  RETRIES,
  SERVICE_GRAMMAR,
  WORD_MS,
  countClaps,
  decide,
  keywordHeard,
  servicePhrase,
  peakLevel,
  roomLevel,
  settled,
  suggestThreshold,
  understood,
} from './claps.js'
import { ATTEMPT_FAILED, RETRY_WORD, SAY_WORD, clapsHeard, keywordLine, retryClaps } from './lines.js'

const TAIL_MS = 300 // the end of our own voice still in the room
const RESTART_MS = 5000

export function createVoiceListener({ ears, speech, blocked, onAlert, onStatus, onReading = () => {}, timers = globalThis }) {
  let running = false
  let threshold = null
  let rooms = [] // the room level of the calibration and of the quiet keyword windows
  const pause = (ms) => new Promise((r) => timers.setTimeout(r, ms))
  const status = (state, line = '') => running && onStatus(state, line)
  const dropped = () => !running || blocked()

  async function quietRoom() {
    while (running && speech.speaking()) {
      await speech.wait()
      await pause(TAIL_MS)
    }
  }

  // One recording, or null if it must not be used.
  async function capture(ms, grammar, alternatives) {
    await quietRoom()
    if (dropped()) return null
    const before = speech.generation()
    const heard = await ears.capture({ ms, recognise: !!grammar, grammar, alternatives })
    return dropped() || speech.generation() !== before ? null : heard
  }

  function say(state, line) {
    status(state, line)
    speech.say(line, state !== 'word')
  }

  // The claps, then the word, with one more go. Ends quietly if anything interrupts.
  async function attempt() {
    say('claps', keywordLine(CLAPS_NEEDED))
    let retries = RETRIES
    const again = (line) => {
      if (retries-- > 0) {
        say('claps', line)
        return true
      }
      say('failed', ATTEMPT_FAILED)
      return false
    }
    for (;;) {
      const clapping = await capture(CLAP_MS)
      if (!clapping) return
      const count = countClaps(clapping.energies, threshold)
      onReading({ claps: { count, peak: peakLevel(clapping.energies), threshold } })
      if (count < CLAPS_NEEDED) {
        if (again(retryClaps(count, CLAPS_NEEDED))) continue
        return
      }
      say('claps', clapsHeard(count))
      say('word', SAY_WORD)
      const spoken = await capture(WORD_MS, SERVICE_GRAMMAR, ALTERNATIVES)
      if (!spoken) return
      const phrase = servicePhrase(spoken.text, spoken.listed, spoken.guesses)
      if (!understood(phrase)) {
        if (again(RETRY_WORD)) continue
        return
      }
      onAlert({ clapCount: count, ...decide(phrase, count) })
      return
    }
  }

  async function run() {
    while (running) {
      try {
        status('starting')
        await ears.open()
        await quietRoom()
        if (!running) break
        rooms = [roomLevel(settled((await ears.capture({ ms: CALIBRATE_MS, recognise: false })).energies))]
        threshold = suggestThreshold(rooms)
        status('ready')
        let last = 'ready'
        while (running) {
          if (blocked()) {
            await pause(200)
            continue
          }
          const heard = await capture(KEYWORD_MS, KEYWORD_GRAMMAR)
          if (!heard) continue
          // nothing was said: a sample of the room as it is now
          if (!heard.text && heard.energies.length) {
            rooms = [...rooms, roomLevel(heard.energies)].slice(-QUIET_WINDOWS)
            threshold = suggestThreshold(rooms)
          }
          const hit = keywordHeard(heard.text, heard.listed)
          onReading({ keyword: { text: heard.text, hit, room: Math.round(roomLevel(heard.energies)), threshold } })
          if (hit) {
            await attempt()
            last = 'attempt'
          } else if (last !== 'ready') {
            // what went wrong stays on screen for one more window
            status('ready')
            last = 'ready'
          }
        }
      } catch (e) {
        if (!running) break
        status('error', e?.message || 'The microphone stopped.')
        await ears.close().catch(() => {})
        await pause(RESTART_MS)
      }
    }
  }

  return {
    start() {
      if (running) return
      running = true
      run()
    },
    stop() {
      running = false
      return ears.close().catch(() => {})
    },
  }
}
