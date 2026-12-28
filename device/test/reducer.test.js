import test from 'node:test'
import assert from 'node:assert/strict'
import { initialState, reduce, parseFrame, needsSetup, MAX_EVENTS } from '../src/lib/reducer.js'
import { eventSentence } from '../src/lib/sentences.js'
import { resolveWsUrl, backoffDelay, DEFAULT_WS } from '../src/lib/protocol.js'

const run = (...a) => a.reduce(reduce, initialState)

test('state frame', () => {
  const s = run({ type: 'state', state: 'countdown', claps: 2, required: 2, countdown: 7, countdown_total: 8, message: 'x', category: 'health' })
  assert.equal(s.engine.state, 'countdown')
  assert.equal(s.engine.countdown, 7)
  assert.equal(s.engine.category, 'health')
  assert.equal(run({ type: 'state', state: 'bogus' }).engine.state, 'idle')
})
test('link frame', () => {
  assert.deepEqual(run({ type: 'link', status: 'linked', household: 'H' }).link, { status: 'linked', household: 'H' })
  assert.equal(run({ type: 'link', status: 'weird' }).link.status, 'offline')
})
test('spool frame', () => {
  assert.equal(run({ type: 'spool', count: 3 }).spool, 3)
  assert.equal(run({ type: 'spool', count: -2 }).spool, 0)
})
test('event frame: newest first, capped', () => {
  let s = run({ type: 'event', ts: 1, kind: 'keyword', text: 'a', data: {} }, { type: 'event', ts: 2, kind: 'clap', text: 'b', data: { count: 1 } })
  assert.equal(s.events[0].kind, 'clap')
  for (let i = 0; i < MAX_EVENTS + 10; i++) s = reduce(s, { type: 'event', ts: i, kind: 'clap', text: '', data: {} })
  assert.equal(s.events.length, MAX_EVENTS)
})
test('config frame + needsSetup', () => {
  const s = run({ type: 'config', config: { keyword: 'k', device_token_masked: '' } })
  assert.equal(s.config.keyword, 'k')
  assert.equal(needsSetup(s.config), true)
  assert.equal(needsSetup({ device_token_masked: '****abcd' }), false)
  assert.equal(needsSetup(null), false)
})
test('level frame clamps', () => {
  assert.equal(run({ type: 'level', value: 0.4 }).level, 0.4)
  assert.equal(run({ type: 'level', value: 7 }).level, 1)
})
test('mics frame', () => {
  const s = run({ type: 'mics', devices: [{ id: 0, name: 'A' }, { name: 'no id' }] })
  assert.deepEqual(s.mics, [{ id: '0', name: 'A' }])
})
test('calibration frame', () => {
  assert.deepEqual(run({ type: 'calibration', status: 'done', threshold: 1800 }).calibration, { status: 'done', threshold: 1800 })
  assert.equal(run({ type: 'calibration', status: 'started', threshold: null }).calibration.status, 'started')
})
test('link_result frame', () => {
  assert.deepEqual(run({ type: 'link_result', ok: true, household: 'H', error: null }).linkResult, { ok: true, household: 'H', error: null })
  assert.equal(run({ type: 'link_result', ok: false, household: null, error: 'bad' }).linkResult.ok, false)
})
test('test_result frame', () => {
  assert.deepEqual(run({ type: 'test_result', ok: true, detail: 'fine' }).testResult, { ok: true, detail: 'fine' })
})
test('unknown / malformed frames are ignored', () => {
  assert.equal(reduce(initialState, { type: 'nope' }), initialState)
  assert.equal(reduce(initialState, null), initialState)
  assert.equal(parseFrame('not json'), null)
  assert.equal(parseFrame('{"a":1}'), null)
  assert.equal(parseFrame('{"type":"spool","count":1}').count, 1)
})
test('ui actions', () => {
  assert.equal(run({ type: 'ui/conn', status: 'open' }).conn, 'open')
  assert.equal(run({ type: 'link_result', ok: true }, { type: 'ui/clear_link_result' }).linkResult, null)
})
test('sentences are human, never raw objects', () => {
  const e = (kind, data = {}, text = '') => eventSentence({ kind, data, text })
  assert.equal(e('keyword', { phrase: 'help me' }), 'Keyword heard: "help me"')
  assert.equal(e('clap', { count: 2, required: 2 }), '2 of 2 claps heard')
  assert.equal(e('modifier', { category: 'health' }), 'Category chosen: Health')
  assert.equal(e('activation', { countdown: 8 }), 'Countdown started - alert in 8 seconds')
  assert.equal(e('cancelled'), 'Cancelled - no one was alerted')
  assert.equal(e('sent', { category: 'health' }), 'Alert sent (Health)')
  for (const k of ['keyword', 'clap', 'modifier', 'activation', 'cancelled', 'sent', 'error', 'zzz'])
    assert.ok(!e(k, { nested: { a: 1 } }).includes('[object'))
})
test('ws url + backoff', () => {
  assert.equal(resolveWsUrl(''), DEFAULT_WS)
  assert.equal(resolveWsUrl('?ws=ws://10.0.0.2:9000/ws'), 'ws://10.0.0.2:9000/ws')
  assert.equal(resolveWsUrl('?ws=javascript:alert(1)'), DEFAULT_WS)
  assert.ok(backoffDelay(0) < backoffDelay(3))
  assert.equal(backoffDelay(50), 15000)
})

// ---- live feedback frames
import { isHearing, levelWord, windowLabel, heardVisible, heardLabel, micInfo, clapDots, HEARD_FADE_MS } from '../src/lib/feedback.js'

test('level frame: threshold + source, old shape still works', () => {
  const s = run({ type: 'level', value: 0.3, threshold: 0.5, source: 'mic', _at: 1000 })
  assert.deepEqual(s.levelMeta, { threshold: 0.5, source: 'mic', at: 1000 })
  const old = run({ type: 'level', value: 0.3 }) // pre-feature frame
  assert.equal(old.level, 0.3)
  assert.equal(old.levelMeta.threshold, null)
  assert.equal(old.levelMeta.source, null)
  assert.equal(run({ type: 'level', value: 0.2, threshold: 9, source: 'weird' }).levelMeta.threshold, 1)
})
test('heard frame: last phrase + timeline sentence', () => {
  const s = run(
    { type: 'heard', stage: 'keyword', text: 'good morning', matched: false, ts: 5, _at: 10 },
    { type: 'heard', stage: 'keyword', text: 'please help', matched: true, ts: 6, _at: 20 },
  )
  assert.deepEqual(s.heard, { stage: 'keyword', text: 'please help', matched: true, ts: 6, at: 20 })
  assert.equal(s.events.length, 2)
  assert.equal(eventSentence(s.events[1]), 'Heard "good morning" - not the keyword')
  assert.equal(eventSentence(s.events[0]), 'Heard "please help" - keyword matched')
  const m = run({ type: 'heard', stage: 'modifier', text: 'fire', matched: true, ts: 1 })
  assert.equal(eventSentence(m.events[0]), 'Heard "fire" - category recognised')
  assert.equal(eventSentence(run({ type: 'heard', stage: 'modifier', text: 'xx', matched: false }).events[0]), 'Heard "xx" - not a category')
  assert.equal(run({ type: 'heard', stage: 'keyword', text: '  ', matched: true }).heard, null) // empty ignored
})
test('window frame', () => {
  assert.deepEqual(run({ type: 'window', name: 'claps', seconds_left: 4.5, _at: 7 }).window, { name: 'claps', seconds_left: 4.5, at: 7 })
  assert.equal(run({ type: 'window', name: 'idle', seconds_left: 3 }).window.seconds_left, null)
  assert.equal(run({ type: 'window', name: 'zzz', seconds_left: 3 }).window.name, 'idle')
})
test('mic frame', () => {
  assert.deepEqual(run({ type: 'mic', status: 'live', name: 'USB' }).mic, { status: 'live', name: 'USB', detail: null })
  assert.equal(run({ type: 'mic', status: 'simulated', name: null }).mic.status, 'simulated')
  assert.equal(run({ type: 'mic', status: 'error', name: 'x', detail: 'stream closed' }).mic.detail, 'stream closed')
  assert.equal(run({ type: 'mic', status: 'bogus' }).mic.status, 'unavailable')
  assert.equal(initialState.mic.status, 'unknown') // an old engine never sends it
})
test('feedback helpers', () => {
  assert.equal(isHearing(0.01, 0.4), false)
  assert.equal(isHearing(0.25, 0.4), true)
  assert.equal(isHearing(0.05, null), true)
  const mic = { status: 'live' }
  const fresh = { threshold: 0.4, at: 1000 }
  assert.equal(levelWord({ mic, level: 0.3, levelMeta: fresh, window: { name: 'idle' }, now: 1200 }), 'Hearing sound')
  assert.equal(levelWord({ mic, level: 0.01, levelMeta: fresh, window: { name: 'idle' }, now: 1200 }), 'Quiet')
  assert.equal(levelWord({ mic, level: 0.3, levelMeta: fresh, window: { name: 'keyword', seconds_left: 0 }, now: 9000 }), 'Recognising speech...')
  assert.equal(levelWord({ mic, level: 0.3, levelMeta: fresh, window: { name: 'idle' }, now: 9000 }), 'Waiting for audio')
  assert.match(levelWord({ mic: { status: 'simulated' }, level: 0, levelMeta: fresh, window: {}, now: 1 }), /simulated/)
  assert.equal(windowLabel({ name: 'claps', seconds_left: 2.2 }), 'Clap now - 3 s left')
  assert.equal(windowLabel({ name: 'idle', seconds_left: null }), null)
  assert.equal(heardVisible({ at: 0 }, HEARD_FADE_MS - 1), true)
  assert.equal(heardVisible({ at: 0 }, HEARD_FADE_MS + 1), false)
  assert.equal(heardLabel({ stage: 'keyword', matched: false }), 'not matched')
  assert.equal(micInfo({ status: 'simulated' }).label, 'Simulated (no mic)')
  assert.ok(micInfo({ status: 'unavailable' }).help)
  assert.deepEqual(clapDots(1, 2), [true, false])
})
