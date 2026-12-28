import test from 'node:test'
import assert from 'node:assert/strict'
import { initialState, reduce } from '../src/lib/reducer.js'
import { ALERT_STATUSES, alertText, canMarkFalse } from '../src/lib/alertText.js'
import { msg } from '../src/lib/protocol.js'

const frame = (status, extra = {}) => ({ type: 'alert', status, event_id: 4, unit: null, ...extra })

test('alert frames are kept, unknown statuses ignored', () => {
  const s = reduce(initialState, frame('accepted', { unit: 'fire' }))
  assert.deepEqual(s.alert, { status: 'accepted', event_id: 4, unit: 'fire' })
  assert.equal(reduce(s, frame('bogus')), s)
})

test('a reconnect drops a stale alert; close hides it', () => {
  const s = reduce(initialState, frame('sent'))
  assert.equal(reduce(s, { type: 'ui/conn', status: 'open' }).alert, null)
  assert.equal(reduce(s, { type: 'ui/close_alert' }).alert, null)
})

test('only "accepted" says help is coming', () => {
  for (const status of ALERT_STATUSES) {
    const { line, icon } = alertText(frame(status))
    assert.ok(line && icon, status)
    assert.equal(/on the way/i.test(line), status === 'accepted', status)
  }
  assert.equal(alertText(frame('accepted', { unit: 'police' })).line, 'A police responder accepted. Help is on the way.')
  assert.equal(alertText(frame('accepted')).line, 'A responder accepted. Help is on the way.')
  assert.equal(alertText(frame('accepted', { unit: 'Control room' })).line, 'The control room accepted. Help is on the way.')
  assert.equal(alertText(frame('cancelled')).line, 'Alert cancelled. No one was alerted.')
})

test('false alarm only for a delivered, open alert', () => {
  assert.ok(canMarkFalse(frame('escalated')))
  for (const s of ['sending', 'queued', 'resolved', 'cancelled', 'false_alarm']) assert.ok(!canMarkFalse(frame(s)), s)
  assert.ok(!canMarkFalse(frame('sent', { event_id: null })))
  assert.deepEqual(msg.button(), { type: 'button' })
  assert.deepEqual(msg.falseAlarm(), { type: 'false_alarm' })
})

test('a false alarm the server did not take is shown, and cleared by the next status', () => {
  const s = reduce(initialState, frame('sent', { false_alarm_failed: true }))
  assert.equal(s.alert.falseAlarmFailed, true)
  assert.equal(reduce(s, frame('false_alarm')).alert.falseAlarmFailed, undefined)
})

test('cancelling a second countdown does not claim no one was alerted', () => {
  const s = reduce(initialState, frame('cancelled', { earlier_open: true }))
  assert.equal(alertText(s.alert).line, 'New alert cancelled. Your earlier alert is still open.')
})

test('a false alarm by someone else tells the person to press HELP', () => {
  const theirs = reduce(initialState, frame('false_alarm', { by_others: true })).alert
  assert.match(alertText(theirs).line, /press HELP/)
  const own = reduce(initialState, frame('false_alarm')).alert
  assert.equal(alertText(own).line, 'Marked as a false alarm.')
})
