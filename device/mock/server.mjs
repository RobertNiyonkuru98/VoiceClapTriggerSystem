// Dev-only mock of the local Python engine. ws://127.0.0.1:8770/ws
// Usage: node mock/server.mjs   (env: PORT, MOCK_SPEED=1 -> 1s ticks; 0.05 -> fast, used by check.mjs)
//
// Scripted behaviour of "simulate" (cycles per run):
//   run 1: full flow, countdown expires -> sent
//   run 2: link drops mid-flow -> sent is spooled (offline badge, spool=1)
//   run 3: link comes back, spool flushes to 0, full flow -> sent
// Press CANCEL in any countdown and the flow stops with "cancelled" (nothing sent).
import { WebSocketServer } from 'ws'

const PORT = Number(process.env.PORT || 8770)
const SPEED = Number(process.env.MOCK_SPEED || 1)
const wait = (ms) => new Promise((r) => setTimeout(r, ms * SPEED))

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
  pushState({ state: baseState(), claps: 0, countdown: null, countdown_total: null, message, category: null })
}

async function countdown(id, category) {
  const total = config.countdown_seconds
  ev('activation', 'Countdown started', { countdown: total, category })
  for (let n = total; n >= 1; n--) {
    pushState({ state: 'countdown', countdown: n, countdown_total: total, message: `Alert in ${n}`, category })
    await wait(1000)
    if (id !== flowId) return false // cancelled
  }
  return true
}

async function deliver(category) {
  if (linkStatus === 'linked') {
    ev('sent', 'Alert sent', { category })
  } else {
    spool += 1
    pushSpool()
    ev('sent', 'Alert saved, will send when online', { category, spooled: true })
  }
  pushState({ state: 'sent', countdown: null, message: 'Alert sent', category })
  await wait(3500)
}

async function runFlow(id, { skipInput = false, category = 'health' } = {}) {
  if (!skipInput) {
    pushState({ state: 'listening', claps: 0, message: 'Listening' })
    await wait(800)
    if (id !== flowId) return
    ev('keyword', 'Keyword heard', { phrase: config.keyword })
    pushState({ state: 'collecting_claps', claps: 0, message: 'Keyword heard' })
    for (let c = 1; c <= config.required_claps; c++) {
      await wait(700)
      if (id !== flowId) return
      ev('clap', `Clap ${c}`, { count: c, required: config.required_claps })
      pushState({ state: 'collecting_claps', claps: c })
    }
    pushState({ state: 'waiting_modifier', message: 'Waiting for category' })
    await wait(900)
    if (id !== flowId) return
    ev('modifier', 'Modifier heard', { phrase: category, category })
  }
  const done = await countdown(id, category)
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
  pushState({ state: 'cancelled', countdown: null, countdown_total: null, message: 'Cancelled - nothing was sent', category: null })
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

function handle(ws, m) {
  switch (m.type) {
    case 'get_config':
      return send(ws, { type: 'config', config })
    case 'set_config': {
      const c = m.config || {}
      for (const k of ['keyword', 'engine', 'channel', 'backend_url']) if (typeof c[k] === 'string') config[k] = c[k]
      for (const k of ['required_claps', 'clap_window', 'modifier_window', 'countdown_seconds'])
        if (typeof c[k] === 'number') config[k] = c[k]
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
          all({ type: 'level', value: Math.min(1, 0.15 + Math.abs(Math.sin(i)) * 0.3) })
          await wait(150)
        }
        all({ type: 'level', value: 0.05 })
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

const wss = new WebSocketServer({ host: '127.0.0.1', port: PORT, path: '/ws' })
wss.on('connection', (ws) => {
  clients.add(ws)
  send(ws, { type: 'config', config })
  send(ws, { type: 'link', status: linkStatus, household })
  send(ws, { type: 'spool', count: spool })
  send(ws, { type: 'state', required: config.required_claps, ...st })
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
