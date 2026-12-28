import test from 'node:test'
import assert from 'node:assert/strict'
import { initialState, reduce } from '../src/lib/reducer.js'
import { QUESTIONS } from '../src/lib/alertText.js'
import { msg } from '../src/lib/protocol.js'

test('a question shows until the engine clears it; unknown ones are ignored', () => {
  const s = reduce(initialState, { type: 'question', q: 'hurt', event_id: 4 })
  assert.deepEqual(s.question, { q: 'hurt', event_id: 4 })
  assert.equal(reduce(s, { type: 'question', q: null, event_id: null }).question, null)
  assert.equal(reduce(s, { type: 'question', q: 'toString', event_id: 4 }).question, null)
})

test('quiet follows the engine, and a reconnect drops both', () => {
  let s = reduce(initialState, { type: 'quiet', on: true })
  assert.equal(s.quiet, true)
  s = reduce(s, { type: 'question', q: 'situation', event_id: 4 })
  s = reduce(s, { type: 'ui/conn', status: 'open' })
  assert.deepEqual([s.quiet, s.question], [false, null])
})

test('every answer button has a word and an icon', () => {
  for (const q of Object.values(QUESTIONS)) for (const a of q.answers) assert.ok(a.value && a.label && a.icon)
  assert.deepEqual(msg.answer('hurt', 'yes'), { type: 'answer', q: 'hurt', answer: 'yes' })
  assert.deepEqual(msg.quiet(true), { type: 'quiet', on: true })
})
