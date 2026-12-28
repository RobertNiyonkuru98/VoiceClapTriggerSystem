import test from 'node:test'
import assert from 'node:assert/strict'
import { initialState, reduce } from '../src/lib/reducer.js'
import { msg } from '../src/lib/protocol.js'
import { SERVICES, unitService } from '../src/lib/services.js'
import { alertSteps, homePanel } from '../src/lib/homeView.js'

test('each service button names its service; HELP sends none', () => {
  for (const s of SERVICES) assert.deepEqual(msg.button(s), { type: 'button', service: s })
  assert.deepEqual(msg.button(), { type: 'button' })
})

test('the chosen service is kept on state and alert frames, unknown ones are not', () => {
  const cd = { type: 'state', state: 'countdown', countdown: 8, countdown_total: 8 }
  assert.equal(reduce(initialState, { ...cd, service: 'fire' }).engine.service, 'fire')
  assert.ok(!('service' in reduce(initialState, { ...cd, service: 'army' }).engine))
  const a = { type: 'alert', status: 'sent', event_id: 1, unit: null }
  assert.equal(reduce(initialState, { ...a, service: 'health' }).alert.service, 'health')
  assert.ok(!('service' in reduce(initialState, a).alert))
})

test('"Ready" only while the device can hear', () => {
  const engine = { state: 'listening', claps: 0, required: 2, message: '' }
  assert.equal(homePanel(engine, { status: 'live' }).title, 'Ready')
  for (const status of ['unavailable', 'error', 'no_speech']) {
    assert.equal(homePanel(engine, { status }).title, 'Not listening', status)
  }
  assert.equal(homePanel({ ...engine, state: 'idle' }, { status: 'live' }).title, 'Not listening')
})

test('step rows claim no acceptance before the accepted status', () => {
  for (const status of ['sending', 'queued', 'failed', 'sent', 'escalated', 'resolved', 'cancelled', 'false_alarm']) {
    assert.ok(!alertSteps({ status, unit: 'Police' }).some((s) => /accepted/.test(s.text)), status)
  }
  assert.equal(alertSteps({ status: 'accepted', unit: 'Police' }).at(-1).text, 'Police accepted')
  assert.equal(unitService('Police'), 'police')
  assert.equal(unitService('Control room'), null)
})
