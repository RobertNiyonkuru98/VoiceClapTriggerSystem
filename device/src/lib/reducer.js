import { ALERT_STATUSES, PRACTICE, QUESTIONS } from './alertText.js'
import { SERVICES } from './services.js'

// Pure state reducer for the device screen. No React, no DOM: unit-tested with node --test.
// Actions are either a server frame (has a string `type`) or a local action (type starts with "ui/").

export const MAX_EVENTS = 200

export const initialState = {
  conn: 'connecting', // connecting | open | closed
  engine: {
    state: 'idle',
    claps: 0,
    required: 2,
    countdown: null,
    countdown_total: null,
    message: '',
    category: null,
  },
  link: { status: 'offline', household: null },
  spool: 0,
  alert: null, // { status, event_id, unit } from the engine
  question: null, // { q, event_id } while the engine is asking
  quiet: false, // screen only: no speech, no listening
  practice: null, // { stage, service, endsAt } while practising: nothing is sent
  attempt: null, // { stage: 'retry'|'failed', reason, count, required } after a failed voice attempt
  listening: null, // session id while a responder can hear this home
  events: [], // newest first
  config: null,
  level: 0,
  levelMeta: { threshold: null, source: null, at: 0 }, // at = local receive time (ms)
  heard: null, // last recognised phrase { stage, text, matched, ts, at }
  window: { name: 'idle', seconds_left: null, at: 0 },
  mic: { status: 'unknown', name: null, detail: null },
  mics: null, // null = not asked yet
  calibration: { status: 'idle', threshold: null },
  linkResult: null,
  testResult: null,
  connection: null, // { status: 'ok'|'lost'|null, restored, canCut, cut } to the help centre
  power: null, // { state, simulated }; null = the device can not sense its supply
  watch: null, // the door watch as the engine says it; null = the engine has none
  watchError: null, // why the last watch command was refused
  people: null, // the household's trusted people, as the server last said; null = not loaded
}

const STATES = [
  'idle',
  'listening',
  'collecting_claps',
  'waiting_modifier',
  'countdown',
  'sent',
  'cancelled',
]
const LINKS = ['linked', 'connecting', 'offline']

const num = (v, d = null) => (typeof v === 'number' && Number.isFinite(v) ? v : d)
const str = (v, d = '') => (typeof v === 'string' ? v : d)
const clamp01 = (v) => Math.min(1, Math.max(0, v))
// the key exists only when the engine names one of the three services
const serviceOf = (v) => (SERVICES.includes(v) ? { service: v } : {})
// who was messaged about the alert and who says they are coming
function peopleOf(v) {
  if (!v || typeof v !== 'object' || !(num(v.told, 0) > 0)) return {}
  const going = (Array.isArray(v.going) ? v.going : [])
    .filter((p) => p && typeof p.name === 'string' && p.name)
    .map((p) => ({ id: num(p.id), name: p.name, kind: p.kind === 'volunteer' ? 'volunteer' : 'trusted' }))
  return { people: { told: v.told, simulated: v.simulated === true, going } }
}
const POWER_STATES = ['mains', 'battery', 'battery_low', 'unknown']
const BACKUP_STATUSES = ['sent', 'failed', 'no_contacts']
function backupOf(v) {
  if (!v || typeof v !== 'object' || !BACKUP_STATUSES.includes(v.status)) return {}
  const to = (Array.isArray(v.to) ? v.to : [])
    .filter((p) => p && typeof p.name === 'string')
    .map((p) => ({ name: p.name, phone: str(p.phone) }))
  return {
    // only the engine's word that it is real makes it real
    backup: { status: v.status, simulated: v.simulated !== false, to, failed: num(v.failed, 0), text: str(v.text) },
  }
}
const WATCH_STATES = ['off', 'arming', 'armed', 'entry', 'alerted']
const DOORS = ['closed', 'open', 'fault', 'none']
const watchOf = (a) => ({
  state: WATCH_STATES.includes(a.state) ? a.state : 'off',
  mode: a.mode === 'sleeping' || a.mode === 'away' ? a.mode : null,
  silent: a.silent === true,
  secondsLeft: num(a.seconds_left),
  door: DOORS.includes(a.door) ? a.door : 'fault',
  simulated: a.simulated === true,
  pin: a.pin === true,
  notice: typeof a.notice === 'string' ? a.notice : null,
  entrySeconds: num(a.entry_seconds, 30),
  exitSeconds: num(a.exit_seconds, 45),
})
const nowMs = (a) => num(a && a._at, Date.now())
const WINDOWS = ['keyword', 'claps', 'modifier', 'idle']
const MIC_STATUS = ['live', 'simulated', 'unavailable', 'error', 'no_speech']

let localId = 0

export function reduce(state, action) {
  if (!action || typeof action.type !== 'string') return state
  switch (action.type) {
    case 'ui/conn':
      // the engine re-sends an active alert on connect, so never keep a stale one
      return action.status === 'open'
        ? { ...state, conn: action.status, alert: null, question: null, quiet: false, listening: null, practice: null, attempt: null, power: null, connection: null }
        : { ...state, conn: action.status, listening: null }
    case 'ui/close_alert':
      return { ...state, alert: null }
    case 'alert':
      return ALERT_STATUSES.includes(action.status)
        ? {
            ...state,
            alert: {
              status: action.status,
              event_id: num(action.event_id),
              unit: typeof action.unit === 'string' && action.unit ? action.unit : null,
              ...serviceOf(action.service),
              ...(action.source === 'door' ? { source: 'door' } : {}),
              ...peopleOf(action.people),
              ...backupOf(action.backup),
              ...(action.earlier_open === true ? { earlierOpen: true } : {}),
              ...(action.by_others === true ? { byOthers: true } : {}),
              ...(action.false_alarm_failed === true ? { falseAlarmFailed: true } : {}),
            },
          }
        : state
    case 'connection': {
      const status = action.status === 'ok' || action.status === 'lost' ? action.status : null
      const before = state.connection
      return {
        ...state,
        connection: {
          status,
          // back after having been lost: the screen says so for a short while
          restoredAt:
            status !== 'ok' ? null : before?.status === 'lost' ? nowMs(action) : (before?.restoredAt ?? null),
          canCut: action.can_cut === true,
          cut: action.cut === true,
        },
      }
    }
    case 'power': {
      if (!POWER_STATES.includes(action.state)) return state
      const before = state.power
      const back = action.state === 'mains' && ['battery', 'battery_low'].includes(before?.state)
      return {
        ...state,
        power: {
          state: action.state,
          restoredAt: back ? nowMs(action) : action.state === 'mains' ? (before?.restoredAt ?? null) : null,
          simulated: action.simulated === true,
        },
      }
    }
    case 'watch': {
      const w = watchOf(action)
      const same = state.watch && state.watch.state === w.state && state.watch.pin === w.pin
      return { ...state, watch: w, watchError: same ? state.watchError : null }
    }
    case 'watch_result':
      return { ...state, watchError: action.ok === true ? null : str(action.error, 'That did not work.') }
    case 'question':
      return {
        ...state,
        question: Object.hasOwn(QUESTIONS, action.q) ? { q: action.q, event_id: num(action.event_id) } : null,
      }
    case 'listening':
      return { ...state, listening: action.on === true && typeof action.session === 'string' ? action.session : null }
    case 'practice':
      return {
        ...state,
        practice:
          action.on === true
            ? {
                stage: Object.hasOwn(PRACTICE.stages, action.stage) ? action.stage : 'ready',
                ...serviceOf(action.service),
                endsAt: nowMs(action) + Math.max(0, num(action.seconds_left, 0)) * 1000,
              }
            : null,
      }
    case 'attempt':
      return {
        ...state,
        attempt: ['retry', 'failed'].includes(action.stage)
          ? {
              stage: action.stage,
              reason: action.reason === 'word' ? 'word' : 'claps',
              count: num(action.count, 0),
              required: num(action.required, state.engine.required),
            }
          : null,
      }
    case 'quiet':
      return { ...state, quiet: action.on === true }
    case 'people': {
      const error = typeof action.error === 'string' ? action.error : null
      // a refused change keeps the list that is shown
      if (!Array.isArray(action.people)) return { ...state, people: { ...(state.people || { list: null }), error } }
      return {
        ...state,
        people: {
          list: action.people.filter((p) => p && typeof p.name === 'string'),
          cap: num(action.cap, 5),
          sector: str(action.sector),
          volunteersSeeAddress: action.share_address_with_volunteers === true,
          error,
        },
      }
    }
    case 'ui/clear_link_result':
      return { ...state, linkResult: null }
    case 'ui/clear_test_result':
      return { ...state, testResult: null }
    case 'ui/calibration_reset':
      return { ...state, calibration: { status: 'idle', threshold: null }, level: 0 }

    case 'state': {
      const s = STATES.includes(action.state) ? action.state : 'idle'
      return {
        ...state,
        engine: {
          state: s,
          claps: num(action.claps, 0),
          required: num(action.required, state.engine.required),
          countdown: num(action.countdown),
          countdown_total: num(action.countdown_total),
          message: str(action.message),
          category: typeof action.category === 'string' ? action.category : null,
          ...serviceOf(action.service),
        },
      }
    }
    case 'link': {
      const status = LINKS.includes(action.status) ? action.status : 'offline'
      return {
        ...state,
        link: { status, household: typeof action.household === 'string' ? action.household : null },
      }
    }
    case 'spool':
      return { ...state, spool: Math.max(0, Math.floor(num(action.count, 0))) }
    case 'event': {
      const ev = {
        id: ++localId,
        ts: num(action.ts, Date.now() / 1000),
        kind: str(action.kind, 'error'),
        text: str(action.text),
        data: action.data && typeof action.data === 'object' ? action.data : {},
      }
      return { ...state, events: [ev, ...state.events].slice(0, MAX_EVENTS) }
    }
    case 'config':
      return action.config && typeof action.config === 'object'
        ? { ...state, config: action.config }
        : state
    case 'level':
      return {
        ...state,
        level: clamp01(num(action.value, 0)),
        levelMeta: {
          threshold: num(action.threshold) === null ? null : clamp01(num(action.threshold)),
          source: action.source === 'mic' || action.source === 'calibration' ? action.source : null,
          at: nowMs(action),
        },
      }
    case 'heard': {
      const text = str(action.text).trim()
      if (!text) return state
      const stage = action.stage === 'modifier' ? 'modifier' : 'keyword'
      const matched = action.matched === true
      const ts = num(action.ts, Date.now() / 1000)
      const ev = {
        id: ++localId,
        ts,
        kind: 'heard',
        text,
        data: { stage, text, matched },
      }
      return {
        ...state,
        heard: { stage, text, matched, ts, at: nowMs(action) },
        events: [ev, ...state.events].slice(0, MAX_EVENTS),
      }
    }
    case 'window': {
      const name = WINDOWS.includes(action.name) ? action.name : 'idle'
      return {
        ...state,
        window: { name, seconds_left: name === 'idle' ? null : num(action.seconds_left), at: nowMs(action) },
      }
    }
    case 'mic': {
      const status = MIC_STATUS.includes(action.status) ? action.status : 'unavailable'
      return {
        ...state,
        mic: {
          status,
          name: typeof action.name === 'string' ? action.name : null,
          detail: typeof action.detail === 'string' ? action.detail : null,
        },
      }
    }
    case 'mics':
      return {
        ...state,
        mics: Array.isArray(action.devices)
          ? action.devices
              .filter((d) => d && d.id !== undefined && d.id !== null)
              .map((d) => ({ id: String(d.id), name: str(d.name, String(d.id)) }))
          : [],
      }
    case 'calibration': {
      const status = ['started', 'done', 'error'].includes(action.status) ? action.status : 'error'
      return { ...state, calibration: { status, threshold: num(action.threshold) } }
    }
    case 'link_result':
      return {
        ...state,
        linkResult: {
          ok: action.ok === true,
          household: typeof action.household === 'string' ? action.household : null,
          error: typeof action.error === 'string' ? action.error : null,
        },
      }
    case 'test_result':
      return { ...state, testResult: { ok: action.ok === true, detail: str(action.detail) } }
    default:
      return state // unknown frames are ignored, never thrown on
  }
}

export function parseFrame(raw) {
  try {
    const m = JSON.parse(raw)
    return m && typeof m === 'object' && typeof m.type === 'string' ? m : null
  } catch {
    return null
  }
}

// First run = config has arrived and carries no device token.
export function needsSetup(config) {
  return !!config && !config.device_token_masked
}
