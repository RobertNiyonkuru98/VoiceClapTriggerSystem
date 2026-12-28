// Feeds frames RECORDED from a real run (scripts/ui_bridge_smoke.py against the real Python bridge
// + real backend) through the reducer and sentences. Regenerate with:
//   python scripts/ui_bridge_smoke.py ... --record device/test/fixtures/bridge_frames.jsonl
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { initialState, reduce, needsSetup } from '../src/lib/reducer.js'
import { eventSentence } from '../src/lib/sentences.js'

const rows = readFileSync(fileURLToPath(new URL('./fixtures/bridge_frames.jsonl', import.meta.url)), 'utf8')
  .split('\n')
  .filter(Boolean)
  .map((l) => JSON.parse(l))
const step = (name) => rows.filter((r) => r.step === name).map((r) => r.frame)
const fold = (frames, s = initialState) => frames.reduce(reduce, s)

test('fixture covers every server frame type the UI handles', () => {
  const seen = new Set(rows.map((r) => r.frame.type))
  for (const t of ['state', 'link', 'spool', 'config', 'event', 'mics', 'calibration', 'link_result', 'test_result']) {
    assert.ok(seen.has(t), `no recorded ${t} frame`)
  }
})

test('snapshot: linked pill with the household name, config masked, no setup wizard', () => {
  const s = fold(step('snapshot'))
  assert.equal(s.link.status, 'linked')
  assert.equal(s.link.household, 'Test Home (Rwanda)')
  assert.equal(needsSetup(s.config), false)
  assert.match(s.config.device_token_masked, /^\*+\w{4}$/)
  assert.equal(s.config.mic, null)
  assert.equal(s.engine.state === 'idle' || s.engine.state === 'listening', true)
})

test('link_check results: ok with household, rejected, invalid', () => {
  const results = step('link_check').map((f) => reduce(initialState, f).linkResult)
  assert.deepEqual(results[0], { ok: true, household: 'Test Home (Rwanda)', error: null })
  assert.equal(results[1].ok, false)
  assert.match(results[1].error, /REJECTED/)
  assert.equal(results[2].ok, false)
  assert.match(results[2].error, /invalid input/)
})

test('mics + mic config round trip (string id), calibration without hardware ends in error', () => {
  assert.deepEqual(fold(step('list_mics')).mics, [])
  const cfgFrames = step('set_config').filter((f) => f.type === 'config')
  assert.equal(fold(cfgFrames).config.mic, '2')
  const cal = step('calibrate')
  assert.equal(fold(cal).calibration.status, 'error')
  assert.equal(fold(cal.filter((f) => f.type === 'config')).config.mic, null)
})

test('cancelled run: countdown numbers, cancelled screen, timeline says no one was alerted and never "Alert sent"', () => {
  const frames = step('simulate_cancel')
  const cd = frames.find((f) => f.type === 'state' && f.state === 'countdown')
  const s = fold([cd])
  assert.equal(s.engine.countdown, 3)
  assert.equal(s.engine.countdown_total, 3)
  assert.equal(s.engine.category, 'fire')
  const end = fold(frames)
  assert.equal(end.engine.state, 'idle')
  const sentences = end.events.map(eventSentence)
  assert.ok(sentences.includes('Cancelled - no one was alerted'), sentences.join(' | '))
  assert.ok(!sentences.some((t) => t.startsWith('Alert sent')), sentences.join(' | '))
  assert.ok(sentences.includes('Countdown started - alert in 3 seconds'), sentences.join(' | '))
})

test('sent run: countdown ticks down, sent screen, "Alert sent (Fire)" once', () => {
  const frames = step('simulate_sent')
  const nums = frames.filter((f) => f.type === 'state' && f.state === 'countdown').map((f) => reduce(initialState, f).engine.countdown)
  assert.deepEqual(nums, [3, 2, 1, 0])
  assert.ok(frames.some((f) => f.type === 'state' && f.state === 'sent'))
  const end = fold(frames)
  const sentences = end.events.map(eventSentence)
  assert.equal(sentences.filter((t) => t === 'Alert sent (Fire)').length, 1, sentences.join(' | '))
})

test('every recorded event frame becomes a plain sentence (never an object dump)', () => {
  for (const r of rows.filter((x) => x.frame.type === 'event')) {
    const s = fold([r.frame])
    const text = eventSentence(s.events[0])
    assert.equal(typeof text, 'string')
    assert.ok(text.length > 0 && !text.includes('[object'), text)
  }
})

test('test_result and bad-input errors', () => {
  assert.equal(fold(step('test_alert')).testResult.ok, true)
  const errs = fold(step('bad_input')).events
  assert.equal(errs.length, 4)
  assert.ok(errs.every((e) => e.kind === 'error' && eventSentence(e).startsWith('Problem:')))
})

test('the full device token never appears in any recorded frame', () => {
  assert.ok(!rows.some((r) => JSON.stringify(r.frame).includes('dev_kigali_123')))
})

// ---- live feedback frames recorded from the real Python bridge + real Listener (fake mic, fake recogniser):
//   python scripts/ui_bridge_smoke.py --fake-listener --record /tmp/x.jsonl
test('live-feedback frames recorded from the bridge fold through the reducer', () => {
  const live = readFileSync(fileURLToPath(new URL('./fixtures/live_frames.jsonl', import.meta.url)), 'utf8')
    .split('\n')
    .filter(Boolean)
    .map((l) => JSON.parse(l).frame)
  const seen = new Set(live.map((f) => f.type))
  for (const t of ['level', 'heard', 'window', 'mic']) assert.ok(seen.has(t), `no recorded ${t} frame`)
  const s = live.reduce(reduce, initialState)
  assert.equal(s.mic.status, 'live') // snapshot said unavailable; the frame after the listener started says live
  assert.ok(s.events.some((e) => e.kind === 'heard' && eventSentence(e) === 'Heard "good morning" - not the keyword'))
  assert.ok(s.events.some((e) => eventSentence(e) === 'Heard "please help me" - keyword matched'))
  for (const f of live.filter((x) => x.type === 'level')) {
    assert.ok(f.value >= 0 && f.value <= 1 && f.source === 'mic')
  }
  for (const e of s.events) assert.ok(!/[{}]|\[object/.test(eventSentence(e)))
})
