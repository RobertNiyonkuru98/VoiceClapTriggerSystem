import { test } from 'node:test'
import assert from 'node:assert/strict'
import { RESTORED_MS, backupLines, statusNotices } from '../src/lib/alertText.js'
import { initialState, reduce } from '../src/lib/reducer.js'

const run = (...frames) => frames.reduce(reduce, initialState)
const keys = (s, now) => statusNotices(s.connection, s.power, now).map((n) => n.key)

test('a lost connection is shown until it returns, then "back" for a short while', () => {
  let s = run({ type: 'connection', status: 'lost', _at: 1000 })
  assert.deepEqual(keys(s, 1000), ['lost'])
  s = reduce(s, { type: 'connection', status: 'ok', _at: 2000 })
  assert.deepEqual(keys(s, 2000), ['back'])
  assert.deepEqual(keys(s, 2000 + RESTORED_MS), [])
})

test('the first connection is not news', () => {
  assert.deepEqual(keys(run({ type: 'connection', status: 'ok', _at: 1 }), 1), [])
})

test('battery, battery low, power back; no sensor shows nothing', () => {
  let s = run({ type: 'power', state: 'mains', _at: 1 })
  assert.deepEqual(keys(s, 1), [])
  s = reduce(s, { type: 'power', state: 'battery', _at: 2 })
  assert.deepEqual(keys(s, 2), ['battery'])
  s = reduce(s, { type: 'power', state: 'battery_low', _at: 3 })
  assert.deepEqual(keys(s, 3), ['battery_low'])
  s = reduce(s, { type: 'power', state: 'mains', _at: 4 })
  assert.deepEqual(keys(s, 4), ['mains'])
  assert.deepEqual(keys(run({ type: 'power', state: 'unknown' }), 1), [])
})

test('the backup text never claims that anyone got it', () => {
  const alert = (backup) => run({ type: 'alert', status: 'queued', backup }).alert
  const to = [{ name: 'Marie', phone: '***001' }]
  const demo = backupLines(alert({ status: 'sent', simulated: true, to }).backup)
  assert.match(demo.title, /no real text/i)
  const real = backupLines(alert({ status: 'sent', simulated: false, to }).backup)
  assert.match(real.line, /do not know/i)
  for (const t of [demo, real]) assert.doesNotMatch(`${t.title} ${t.line}`, /received|delivered|coming/i)
  // a frame that does not say it is real is treated as a demo
  assert.equal(alert({ status: 'sent', to }).backup.simulated, true)
  assert.match(backupLines(alert({ status: 'failed' }).backup).title, /failed/i)
  assert.equal(alert({ status: 'bogus' }).backup, undefined)
})
