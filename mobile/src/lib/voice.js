// Hands-free: the trigger word, then claps, then an optional word, as in mteas/listener.py and
// mteas/emergency_system.py. It only starts the engine's cancellable countdown; it sends nothing.
//   ears:    { open(), capture({ ms, recognise, grammar, alternatives, onlyWith?, unlessWith?, until? })
//              -> { energies, text, listed, guesses }, close() }  (EarsPlugin). `ms` is the longest it
//              records; until(progress) true ends it sooner (ending.js)
//   speech:  createSpeech() - our own voice; a recording it spoke into is thrown away
//   blocked: () => true while a countdown runs or Quiet is on
//   onStatus(state, line): 'starting' | 'ready' | 'claps' | 'word' | 'failed' | 'error'
//   onReading({ claps?, keyword? }): what the last recording measured, for testing on a phone
//   helpThrice: the setting "HELP three times": enough of them start the countdown without claps
import {
  ALTERNATIVES,
  CALIBRATE_MS,
  CLAP_MS,
  CLAPS_NEEDED,
  HELP_SECOND,
  KEYWORD_GRAMMAR,
  KEYWORD_MS,
  QUIET_WINDOWS,
  REPEAT_COUNT,
  REPEAT_WINDOW_MS,
  RETRIES,
  SERVICE_GRAMMAR,
  SERVICE_SECOND,
  WORD_MS,
  countClaps,
  countHelps,
  decide,
  decideRepeat,
  keywordHeard,
  servicePhrase,
  peakLevel,
  roomLevel,
  settled,
  suggestThreshold,
  understood,
} from './claps.js'
import { helpHold, serviceHold, untilClaps, untilSaid } from './ending.js'
import {
  ATTEMPT_FAILED,
  REPEAT_HEARD,
  RETRY_WORD,
  SAY_WORD,
  clapsHeard,
  keywordLine,
  keywordLineRepeat,
  retryClaps,
  retryClapsRepeat,
} from './lines.js'

const TAIL_MS = 300 // the end of our own voice still in the room
const RESTART_MS = 5000

export function createVoiceListener({
  ears,
  speech,
  blocked,
  onAlert,
  onStatus,
  onReading = () => {},
  helpThrice = false,
  now = Date.now,
  timers = globalThis,
}) {
  let running = false
  let threshold = null
  let rooms = [] // the room level of the calibration and of the quiet keyword windows
  let helps = [] // when each recent HELP was heard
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
  async function capture(ms, grammar, { until, ...more } = {}) {
    await quietRoom()
    if (dropped()) return null
    const before = speech.generation()
    const heard = await ears.capture({ ms, recognise: !!grammar, grammar, ...more, ...(until ? { until } : {}) })
    return dropped() || speech.generation() !== before ? null : heard
  }

  function say(state, line) {
    status(state, line)
    speech.say(line, state !== 'word')
  }

  // how many more HELPs would raise the alert (null: the setting is off)
  const helpsNeeded = () => (helpThrice ? REPEAT_COUNT - helps.filter((t) => now() - t <= REPEAT_WINDOW_MS).length : null)

  const service = () =>
    capture(WORD_MS, SERVICE_GRAMMAR, { alternatives: ALTERNATIVES, ...SERVICE_SECOND, until: untilSaid(serviceHold) })

  // Counts the HELPs of a recording (never one the phone spoke into: capture() drops those).
  function enoughHelps(heard) {
    if (!helpThrice) return false
    const at = now()
    for (let n = countHelps(heard.text, heard.listed); n > 0; n--) helps.push(at)
    helps = helps.filter((t) => at - t <= REPEAT_WINDOW_MS)
    return helps.length >= REPEAT_COUNT
  }

  // Three HELPs: no claps wanted. The service is asked for once and may be left out. Once
  // here, only STOP or another countdown ends it: a recording that was lost means "no service".
  async function repeated() {
    helps = []
    say('word', REPEAT_HEARD)
    const spoken = await service()
    if (dropped()) return
    const phrase = spoken ? servicePhrase(spoken.text, spoken.listed, spoken.guesses) : ''
    onAlert({ clapCount: 0, ...decideRepeat(phrase) })
  }

  // The claps, then the word, with one more go. Ends quietly if anything interrupts.
  async function attempt() {
    say('claps', (helpThrice ? keywordLineRepeat : keywordLine)(CLAPS_NEEDED))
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
      // someone who can not clap says HELP instead: then this recording is read for words too
      const clapping = await capture(CLAP_MS, helpThrice ? KEYWORD_GRAMMAR : undefined, {
        ...(helpThrice ? HELP_SECOND : {}),
        until: untilClaps({ threshold, claps: CLAPS_NEEDED, helpsNeeded: helpsNeeded() }),
      })
      if (!clapping) return
      if (enoughHelps(clapping)) return repeated()
      const count = countClaps(clapping.energies, threshold)
      onReading({ claps: { count, peak: peakLevel(clapping.energies), threshold } })
      if (count < CLAPS_NEEDED) {
        if (again((helpThrice ? retryClapsRepeat : retryClaps)(count, CLAPS_NEEDED))) continue
        return
      }
      helps = []
      say('claps', clapsHeard(count))
      say('word', SAY_WORD)
      const spoken = await service()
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
            helps = []
            await pause(200)
            continue
          }
          const heard = await capture(KEYWORD_MS, KEYWORD_GRAMMAR, {
            ...HELP_SECOND,
            until: untilSaid(helpHold(helpsNeeded())),
          })
          if (!heard) continue
          // nothing was said: a sample of the room as it is now
          if (!heard.text && heard.energies.length) {
            rooms = [...rooms, roomLevel(heard.energies)].slice(-QUIET_WINDOWS)
            threshold = suggestThreshold(rooms)
          }
          const hit = keywordHeard(heard.text, heard.listed)
          onReading({ keyword: { text: heard.text, hit, room: Math.round(roomLevel(heard.energies)), threshold } })
          if (hit) {
            await (enoughHelps(heard) ? repeated() : attempt())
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
