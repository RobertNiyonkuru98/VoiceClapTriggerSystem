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
  assert.equal(e('cancelled'), 'Cancelled - nothing was sent')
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
