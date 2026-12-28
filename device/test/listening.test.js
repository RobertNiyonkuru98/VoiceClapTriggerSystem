import test from 'node:test'
import assert from 'node:assert/strict'
import { initialState, reduce } from '../src/lib/reducer.js'
import { msg } from '../src/lib/protocol.js'

const on = () => reduce(initialState, { type: 'listening', on: true, session: 'abc' })

test('nobody can hear by default', () => {
  assert.equal(initialState.listening, null)
  assert.equal(reduce(initialState, { type: 'config', config: { live_listening: true } }).listening, null)
})

test('the sign follows the engine', () => {
  assert.equal(on().listening, 'abc')
  assert.equal(reduce(on(), { type: 'listening', on: false }).listening, null)
  assert.equal(reduce(initialState, { type: 'listening', on: 'yes', session: 'abc' }).listening, null)
})

test('a lost or new engine connection clears the sign', () => {
  for (const status of ['closed', 'connecting', 'open']) {
    assert.equal(reduce(on(), { type: 'ui/conn', status }).listening, null)
  }
})

test('frames to the engine', () => {
  assert.deepEqual(msg.stopListening(), { type: 'stop_listening' })
  assert.deepEqual(msg.listeningShown('abc'), { type: 'listening_shown', session: 'abc' })
})
