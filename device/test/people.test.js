import test from 'node:test'
import assert from 'node:assert/strict'
import { initialState, reduce } from '../src/lib/reducer.js'

const alert = { type: 'alert', status: 'sent', event_id: 7, unit: null }

test('an alert carries who was messaged and who is going', () => {
  const going = [{ id: 1, name: 'Grace', kind: 'trusted' }, { id: 2, kind: 'volunteer' }]
  const s = reduce(initialState, { ...alert, people: { told: 2, simulated: true, going } })
  assert.deepEqual(s.alert.people, { told: 2, simulated: true, going: [going[0]] })
  assert.equal(s.alert.status, 'sent')
  assert.equal(reduce(initialState, { ...alert, people: { told: 0 } }).alert.people, undefined)
})

test('the list is kept when a change is refused', () => {
  const frame = { type: 'people', ok: true, people: [{ id: 1, name: 'Grace' }], cap: 5, sector: null }
  const loaded = reduce(initialState, frame)
  assert.equal(loaded.people.list.length, 1)
  assert.equal(loaded.people.sector, '')
  const refused = reduce(loaded, { type: 'people', ok: false, error: 'You can choose at most 5 people' })
  assert.equal(refused.people.list.length, 1)
  assert.match(refused.people.error, /at most 5/)
  assert.equal(reduce(initialState, { type: 'people', error: 'offline' }).people.list, null)
})
