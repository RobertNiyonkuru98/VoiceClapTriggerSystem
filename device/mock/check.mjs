// Starts the mock server (fast clock), drives it as a client and feeds EVERY frame through the UI reducer.
import { spawn } from 'node:child_process'
import { WebSocket } from 'ws'
import assert from 'node:assert/strict'
import { initialState, reduce, needsSetup } from '../src/lib/reducer.js'
import { eventSentence } from '../src/lib/sentences.js'

const PORT = 18770
const srv = spawn(process.execPath, ['mock/server.mjs'], { env: { ...process.env, PORT, MOCK_SPEED: '0.03' }, stdio: 'inherit' })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
let state = initialState
const types = new Set()
const states = new Set()
let levelsFromMic = false

try {
  await sleep(600)
  const ws = new WebSocket(`ws://127.0.0.1:${PORT}/ws`)
  ws.on('message', (raw) => {
    const f = JSON.parse(raw.toString())
    types.add(f.type)
    if (f.type === 'level' && f.source === 'mic' && typeof f.threshold === 'number') levelsFromMic = true
    if (f.type === 'state') states.add(f.state)
    state = reduce(state, f)
  })
  await new Promise((r) => ws.on('open', r))
  const tx = (o) => ws.send(JSON.stringify(o))
  const until = async (fn, label, ms = 8000) => {
    const t = Date.now()
    while (!fn()) {
      if (Date.now() - t > ms) throw new Error(`timeout: ${label}`)
      await sleep(20)
    }
  }

  await until(() => state.config, 'config')
  assert.equal(needsSetup(state.config), true, 'first run has no token')
  tx({ type: 'people_add', person: { name: 'Grace', phone: '0788111222', relation: 'neighbour', share_address: false } })
  await until(() => state.people?.list.length === 1, 'people')
  tx({ type: 'list_mics' }); await until(() => state.mics?.length, 'mics')
  tx({ type: 'calibrate' }); await until(() => state.calibration.status === 'done', 'calibration')
  tx({ type: 'link_check', backend_url: 'https://x.test', device_token: 'short' }); await until(() => state.linkResult, 'link_result bad')
  assert.equal(state.linkResult.ok, false)
  tx({ type: 'link_check', backend_url: 'https://x.test', device_token: 'tok-1234567890' }); await until(() => state.linkResult?.ok, 'link_result ok')
  tx({ type: 'test_alert' }); await until(() => state.testResult?.ok, 'test_result')
  tx({ type: 'set_config', config: { device_token: 'tok-1234567890', countdown_seconds: 4 } })
  await until(() => state.config.device_token_masked && state.link.status === 'linked', 'config saved')
  assert.ok(!JSON.stringify(state).includes('tok-1234567890'), 'full token never reaches UI state')
  assert.equal(needsSetup(state.config), false)

  // run 1: expiry -> sent
  tx({ type: 'simulate' }); await until(() => state.engine.state === 'countdown', 'countdown')
  await until(() => state.engine.state === 'sent', 'sent')
  await until(() => state.engine.state === 'idle', 'idle 1')
  // run 2: offline -> expiry is spooled
  tx({ type: 'simulate' }); await until(() => state.spool === 1, 'spool 1 (offline run)')
  assert.equal(state.link.status, 'offline')
  await until(() => state.engine.state === 'idle', 'idle 2')
  // run 3: link returns, spool flushed, sent
  tx({ type: 'simulate' }); await until(() => state.engine.state === 'sent', 'sent 3')
  assert.equal(state.link.status, 'linked'); assert.equal(state.spool, 0)
  await until(() => state.engine.state === 'idle', 'idle 3')
  // run 4: cancel path
  tx({ type: 'simulate' }); await until(() => state.engine.state === 'countdown', 'countdown 4')
  tx({ type: 'cancel' }); await until(() => state.engine.state === 'cancelled', 'cancelled')
  assert.equal(state.spool, 0, 'cancel sends nothing')
  await until(() => state.engine.state === 'idle', 'back to idle')
  // manual inject path
  
  tx({ type: 'start' }); await until(() => state.engine.state === 'listening', 'listening')
  tx({ type: 'inject_keyword', phrase: 'help me' }); tx({ type: 'inject_claps', count: 2 }); tx({ type: 'inject_modifier', phrase: 'fire' })
  await until(() => state.engine.state === 'countdown', 'manual countdown')
  tx({ type: 'cancel' }); await until(() => state.engine.state === 'cancelled', 'manual cancel')
  tx({ type: 'stop' })

  // HELP button -> countdown -> sending -> sent -> false alarm
  tx({ type: 'button' }); await until(() => state.engine.state === 'countdown', 'button countdown')
  assert.equal(state.engine.category, 'danger')
  await until(() => state.alert?.status === 'sent', 'alert sent')
  tx({ type: 'false_alarm' }); await until(() => state.alert?.status === 'false_alarm', 'false alarm')

  // a service button names its service all the way through
  await until(() => state.engine.state === 'idle', 'idle 5')
  tx({ type: 'button', service: 'fire' }); await until(() => state.engine.state === 'countdown', 'fire countdown')
  assert.deepEqual([state.engine.category, state.engine.service], ['fire', 'fire'])
  tx({ type: 'cancel' }); await until(() => state.engine.state === 'cancelled', 'fire cancel')

  for (const t of ['alert', 'state', 'link', 'spool', 'event', 'config', 'level', 'mics', 'calibration', 'link_result', 'test_result', 'heard', 'window', 'mic'])
    assert.ok(types.has(t), `mock emitted ${t}`)
  for (const s of ['idle', 'listening', 'collecting_claps', 'waiting_modifier', 'countdown', 'sent', 'cancelled'])
    assert.ok(states.has(s), `mock emitted state ${s}`)
  assert.equal(state.mic.status, 'live')
  assert.ok(state.heard && state.heard.text, 'a heard phrase reached the reducer')
  assert.ok(state.events.some((e) => e.kind === 'heard' && eventSentence(e).includes('not the keyword')), 'unmatched phrase on the timeline')
  assert.ok(levelsFromMic, 'mic level frames carry a threshold')
  for (const e of state.events) assert.ok(!/[{}]|\[object/.test(eventSentence(e)))
  console.log(`OK: ${types.size} frame types, ${states.size} states, ${state.events.length} events handled by reducer`)
  ws.close()
} catch (e) {
  console.error('CHECK FAILED:', e.message)
  process.exitCode = 1
} finally {
  srv.kill()
}
