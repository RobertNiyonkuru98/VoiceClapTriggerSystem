// Dev-only mock of the local Python engine. ws://127.0.0.1:8770/ws
// Usage: node mock/server.mjs   (env: PORT, MOCK_SPEED=1 -> 1s ticks; 0.05 -> fast, used by check.mjs)
//
// Scripted behaviour of "simulate" (cycles per run):
//   run 1: full flow, countdown expires -> sent
//   run 2: link drops mid-flow -> sent is spooled (offline badge, spool=1)
//   run 3: link comes back, spool flushes to 0, full flow -> sent
// Live feedback: `mic` on connect (MOCK_MIC=live|simulated|unavailable|error, default live), `level` ~10/s while
// listening or in a flow (clap bursts during the clap step), `window` and `heard` (one unmatched phrase, then the keyword).
// Press STOP in any countdown and the flow stops with "cancelled" (nothing sent).
import { WebSocketServer } from 'ws'

const PORT = Number(process.env.PORT || 8770)
const SPEED = Number(process.env.MOCK_SPEED || 1)
const wait = (ms) => new Promise((r) => setTimeout(r, ms * SPEED))

const MIC = ['live', 'simulated', 'unavailable', 'error'].includes(process.env.MOCK_MIC) ? process.env.MOCK_MIC : 'live'
const micFrame = () => ({
  type: 'mic',
  status: MIC,
  name: MIC === 'simulated' ? null : 'USB Microphone (mock)',
  ...(MIC === 'unavailable' ? { detail: 'Invalid input device' } : MIC === 'error' ? { detail: 'stream closed' } : {}),
})
let burst = 0 // >0 for a few ticks after a clap
const THRESHOLD = 0.4

const config = {
  keyword: 'help me',
  required_claps: 2,
  clap_window: 3,
  modifier_window: 5,
  countdown_seconds: 8,
  engine: 'vosk',
  channel: 'https',
  backend_url: '',
  mic: null,
  device_token_masked: '', // empty => first-run wizard
  help_three_times: false,
}
let secretToken = ''
let household = null
let linkStatus = 'offline'
let spool = 0
let runCount = 0
let flowId = 0 // bumping this aborts a running flow
let listening = false
let st = { state: 'idle', claps: 0, countdown: null, countdown_total: null, message: '', category: null }
let manual = { keyword: false, claps: 0, category: null }

const clients = new Set()
const send = (ws, o) => ws.readyState === 1 && ws.send(JSON.stringify(o))
const all = (o) => clients.forEach((c) => send(c, o))
const mask = (t) => (t ? `${'*'.repeat(Math.max(0, t.length - 4))}${t.slice(-4)}` : '')

function pushState(patch = {}) {
  st = { ...st, ...patch }
  all({ type: 'state', required: config.required_claps, ...st })
}
const ev = (kind, text, data = {}) => all({ type: 'event', ts: Date.now() / 1000, kind, text, data })
const pushLink = () => all({ type: 'link', status: linkStatus, household })
const pushSpool = () => all({ type: 'spool', count: spool })
const baseState = () => (listening ? 'listening' : 'idle')

function reset(message = '') {
  manual = { keyword: false, claps: 0, category: null }
  pushState({ state: baseState(), claps: 0, countdown: null, countdown_total: null, message, category: null, service: undefined })
}

async function countdown(id, category, chosen) {
  service = chosen
  const total = config.countdown_seconds
  ev('activation', 'Countdown started', { countdown: total, category })
  for (let n = total; n >= 1; n--) {
    pushState({ state: 'countdown', countdown: n, countdown_total: total, message: `Alert in ${n}`, category, service })
    await wait(1000)
    if (id !== flowId) return false // cancelled
  }
  return true
}

// Alert follow-up, as the bridge sends it: sending -> sent -> accepted (or queued when offline).
let alert = null
let alertRun = 0
function pushAlert(status, unit = null, eventId = alert?.event_id ?? null) {
  const frame = { type: 'alert', status, event_id: eventId, unit, service }
  if (status !== 'cancelled') alert = ['resolved', 'false_alarm'].includes(status) ? null : frame
  all(frame)
}
async function followUp(run) {
  await wait(1500)
  if (run === alertRun && alert?.status === 'sent') pushAlert('escalated')
  await wait(4000)
  if (run === alertRun && alert?.status === 'escalated') pushAlert('accepted', 'health')
}

let question = null
let quiet = false
const ask = (eventId, q) => {
  question = q ? { type: 'question', q, event_id: eventId } : null
  all(question || { type: 'question', q: null, event_id: null })
}

async function deliver(category) {
  const run = ++alertRun
  pushAlert('sending', null, null)
  if (linkStatus === 'linked') {
    ev('sent', 'Alert sent', { category })
    pushAlert('sent', null, run)
    followUp(run)
    ask(run, 'hurt')
  } else {
    pushAlert('queued')
    spool += 1
    pushSpool()
    ev('sent', 'Alert saved, will send when online', { category, spooled: true })
  }
  pushState({ state: 'sent', countdown: null, message: 'Alert sent', category, service })
  await wait(3500)
}

const SERVICES = ['police', 'health', 'fire']
const serviceOf = (c) => (c === 'danger' ? 'police' : SERVICES.includes(c) ? c : undefined)
let service // the sign the screen shows; undefined for HELP

const win = (name, seconds_left = null) => all({ type: 'window', name, seconds_left })
const heard = (stage, text, matched) => all({ type: 'heard', stage, text, matched, ts: Date.now() / 1000 })

async function runFlow(id, { skipInput = false, category = 'health', chosen = serviceOf(category) } = {}) {
  if (!skipInput) {
    pushState({ state: 'listening', claps: 0, message: 'Listening' })
    win('keyword', 5)
    await wait(500)
    win('keyword', 0)
    await wait(300)
    if (id !== flowId) return
    heard('keyword', 'good morning everyone', false)
    win('keyword', 5)
    await wait(800)
    if (id !== flowId) return
    heard('keyword', `please ${config.keyword}`, true)
    ev('keyword', 'Keyword heard', { phrase: config.keyword })
    pushState({ state: 'collecting_claps', claps: 0, message: 'Keyword heard' })
    for (let c = 1; c <= config.required_claps; c++) {
      win('claps', Math.max(0, config.clap_window - c))
      await wait(700)
      if (id !== flowId) return
      burst = 3
      ev('clap', `Clap ${c}`, { count: c, required: config.required_claps })
      pushState({ state: 'collecting_claps', claps: c })
    }
    win('idle')
    pushState({ state: 'waiting_modifier', message: 'Waiting for category' })
    win('modifier', config.modifier_window)
    await wait(900)
    if (id !== flowId) return
    heard('modifier', category, true)
    win('idle')
    ev('modifier', 'Modifier heard', { phrase: category, category })
  }
  const done = await countdown(id, category, chosen)
  if (!done) return
  await deliver(category)
  if (id !== flowId) return
  reset()
}

function cancelFlow() {
  const wasActive = st.state !== 'idle' && st.state !== 'listening'
  flowId++
  if (!wasActive) return
  ev('cancelled', 'Cancelled', {})
  pushAlert('cancelled', null, null)
  pushState({ state: 'cancelled', countdown: null, countdown_total: null, message: 'Cancelled - no one was alerted', category: null, service: undefined })
  const id = flowId
  wait(3000).then(() => id === flowId && reset())
}

async function simulate() {
  const id = ++flowId
  runCount += 1
  const phase = ((runCount - 1) % 3) + 1
  if (phase === 2) {
    linkStatus = 'offline'
    pushLink()
  }
  if (phase === 3) {
    linkStatus = 'connecting'
    pushLink()
    await wait(1000)
    linkStatus = 'linked'
    pushLink()
    spool = 0
    pushSpool()
  } else if (phase === 1 && household) {
    linkStatus = 'linked'
    pushLink()
  }
  await runFlow(id)
}

// people around the home, kept in memory
const home = { people: [], sector: '', share_address_with_volunteers: false }
let personId = 0

function handle(ws, m) {
  switch (m.type) {
    case 'people':
    case 'people_add':
    case 'people_remove':
    case 'people_settings': {
      let error = null
      if (m.type === 'people_add') {
        if (home.people.length >= 5) error = 'You can choose at most 5 people'
        else home.people.push({ ...m.person, id: ++personId })
      }
      if (m.type === 'people_remove') home.people = home.people.filter((p) => p.id !== m.id)
      if (m.type === 'people_settings') for (const k of ['sector', 'share_address_with_volunteers']) if (k in m) home[k] = m[k]
      return send(ws, { type: 'people', ok: !error, error, cap: 5, ...home })
    }
    case 'get_config':
      return send(ws, { type: 'config', config })
    case 'set_config': {
      const c = m.config || {}
      for (const k of ['keyword', 'engine', 'channel', 'backend_url']) if (typeof c[k] === 'string') config[k] = c[k]
      for (const k of ['required_claps', 'clap_window', 'modifier_window', 'countdown_seconds'])
        if (typeof c[k] === 'number') config[k] = c[k]
      if (typeof c.help_three_times === 'boolean') config.help_three_times = c.help_three_times
      if ('mic' in c) {
        // real bridge: string id -> int, null/''/'default' = system default, anything else is rejected
        if (c.mic === null || c.mic === '' || c.mic === 'default') config.mic = null
        else if (typeof c.mic === 'string' && /^\d{1,4}$/.test(c.mic)) config.mic = c.mic
        else return send(ws, { type: 'event', ts: Date.now() / 1000, kind: 'error', text: 'config rejected - mic: must be a device id (a whole number)', data: {} })
      }
      if (typeof c.device_token === 'string' && c.device_token) {
        secretToken = c.device_token
        config.device_token_masked = mask(secretToken)
        household = household || 'Okafor Household'
        linkStatus = 'linked'
        pushLink()
      }
      return all({ type: 'config', config })
    }
    case 'start':
      listening = true
      if (st.state === 'idle') reset('Listening')
      return
    case 'stop':
      listening = false
      flowId++
      return reset()
    case 'cancel':
      return cancelFlow()
    case 'button':
      if (st.state === 'countdown') return
      return void runFlow(++flowId, {
        skipInput: true,
        category: SERVICES.includes(m.service) ? m.service : 'danger',
        chosen: SERVICES.includes(m.service) ? m.service : undefined,
      })
    case 'false_alarm':
      if (alert?.event_id != null) {
        ask(null, null)
        pushAlert('false_alarm')
      }
      return
    case 'answer':
      if (question?.q === m.q) ask(question.event_id, m.q === 'hurt' && !service ? 'situation' : null)
      return
    case 'quiet':
      quiet = m.on === true
      return all({ type: 'quiet', on: quiet })
    case 'simulate':
      return void simulate()
    case 'inject_keyword':
      flowId++
      manual = { keyword: true, claps: 0, category: null }
      ev('keyword', 'Keyword heard', { phrase: m.phrase })
      return pushState({ state: 'collecting_claps', claps: 0, message: 'Keyword heard' })
    case 'inject_claps': {
      if (!manual.keyword) return
      const n = Math.max(1, Number(m.count) || 1)
      manual.claps = n
      ev('clap', `Clap ${n}`, { count: n, required: config.required_claps })
      return pushState(
        n >= config.required_claps
          ? { state: 'waiting_modifier', claps: n, message: 'Waiting for category' }
          : { state: 'collecting_claps', claps: n },
      )
    }
    case 'inject_modifier': {
      if (!manual.keyword) return
      const category = String(m.phrase || 'health').toLowerCase()
      ev('modifier', 'Modifier heard', { phrase: m.phrase, category })
      return void runFlow(++flowId, { skipInput: true, category })
    }
    case 'list_mics':
      return send(ws, {
        type: 'mics',
        devices: [
          { id: '0', name: 'USB Microphone (mock)' },
          { id: '1', name: 'Built-in Audio (mock)' },
        ],
      })
    case 'calibrate':
      return void (async () => {
        all({ type: 'calibration', status: 'started', threshold: null })
        for (let i = 0; i < 12; i++) {
          all({ type: 'level', value: Math.min(1, 0.15 + Math.abs(Math.sin(i)) * 0.3), threshold: null, source: 'calibration' })
          await wait(150)
        }
        all({ type: 'level', value: 0.05, threshold: null, source: 'calibration' })
        all({ type: 'calibration', status: 'done', threshold: 1800 })
      })()
    case 'link_check':
      return void (async () => {
        await wait(600)
        const ok = /^https?:\/\//.test(m.backend_url || '') && (m.device_token || '').length >= 8
        send(ws, ok
          ? { type: 'link_result', ok: true, household: 'Okafor Household', error: null }
          : { type: 'link_result', ok: false, household: null, error: 'Token not recognised (mock: needs http(s) URL and 8+ character token)' })
        if (ok) household = 'Okafor Household'
      })()
    case 'test_alert':
      return void (async () => {
        await wait(900)
        send(ws, { type: 'test_result', ok: true, detail: 'Dry run reached the service. Nothing was dispatched.' })
      })()
    default:
      return undefined
  }
}

// ~10 level frames per second while listening or in a flow (like the bridge: only when the mic is live)
setInterval(() => {
  if (MIC !== 'live' || (!listening && st.state === 'idle')) return
  const noise = 0.04 + Math.random() * 0.08
  const value = burst > 0 ? 0.55 + Math.random() * 0.3 : noise
  if (burst > 0) burst -= 1
  all({ type: 'level', value: Math.round(value * 1000) / 1000, threshold: THRESHOLD, source: 'mic' })
}, 100).unref()

const wss = new WebSocketServer({ host: '127.0.0.1', port: PORT, path: '/ws' })
wss.on('connection', (ws) => {
  clients.add(ws)
  send(ws, { type: 'config', config })
  send(ws, { type: 'link', status: linkStatus, household })
  send(ws, { type: 'spool', count: spool })
  send(ws, { type: 'state', required: config.required_claps, ...st })
  send(ws, micFrame())
  if (alert) send(ws, alert)
  if (question) send(ws, question)
  if (quiet) send(ws, { type: 'quiet', on: true })
  ws.on('message', (raw) => {
    try {
      const m = JSON.parse(raw.toString())
      if (m && typeof m.type === 'string') handle(ws, m)
    } catch {
      /* ignore malformed frames, like the real engine should */
    }
  })
  ws.on('close', () => clients.delete(ws))
})
wss.on('listening', () => console.log(`mock engine on ws://127.0.0.1:${PORT}/ws (speed ${SPEED})`))
