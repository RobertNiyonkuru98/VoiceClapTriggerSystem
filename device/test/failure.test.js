import test from 'node:test'
import assert from 'node:assert/strict'
import { initialState, reduce } from '../src/lib/reducer.js'
import { homePanel } from '../src/lib/homeView.js'
import { msg } from '../src/lib/protocol.js'
import { eventSentence } from '../src/lib/sentences.js'
import { ATTEMPT, PRACTICE } from '../src/lib/alertText.js'

const run = (...a) => a.reduce(reduce, initialState)
const mic = { status: 'live' }
const panel = (s) => homePanel(s.engine, mic, s.attempt, s.practice)
const state = (name) => ({ type: 'state', state: name })
const HELPING = /help is (on the way|coming)/i

test('button frames: plain ones are unchanged, silent and real are explicit', () => {
  assert.deepEqual(msg.button(), { type: 'button' })
  assert.deepEqual(msg.button('fire'), { type: 'button', service: 'fire' })
  assert.deepEqual(msg.button(undefined, { silent: true, real: false }), { type: 'button', silent: true })
  assert.deepEqual(msg.button(undefined, { real: true }), { type: 'button', real: true })
})

test('a retry says what went wrong', () => {
  const s = run(state('collecting_claps'), { type: 'attempt', stage: 'retry', reason: 'claps', count: 1, required: 2 })
  assert.equal(panel(s).title, 'Clap again')
  assert.equal(panel(s).line, 'I heard 1 clap. Clap 2 times again.')
  assert.equal(ATTEMPT.claps(0, 2), 'I did not hear a clap. Clap 2 times again.')
  const word = run(state('collecting_claps'), { type: 'attempt', stage: 'retry', reason: 'word', count: 2, required: 2 })
  assert.equal(panel(word).line, ATTEMPT.word)
})

test('after the retry: nothing was sent, and how to use HELP', () => {
  const s = run({ type: 'attempt', stage: 'failed', reason: 'claps', count: 0, required: 2 }, state('idle'))
  assert.equal(panel(s).title, 'That did not work')
  assert.match(panel(s).line, /No new alert was sent.*HELP/)
  assert.equal(run({ type: 'attempt', stage: 'failed' }, { type: 'attempt', stage: null }).attempt, null)
})

test('practice frames, and every practice stage is labelled', () => {
  const s = run({ type: 'practice', on: true, stage: 'coming', service: 'fire', seconds_left: 120, _at: 1000 })
  assert.deepEqual(s.practice, { stage: 'coming', service: 'fire', endsAt: 121000 })
  assert.equal(reduce(s, { type: 'practice', on: false }).practice, null)
  assert.equal(reduce(s, { type: 'ui/conn', status: 'open' }).practice, null)
  assert.equal(run({ type: 'practice', on: true, stage: 'bogus' }).practice.stage, 'ready')
  for (const [name, stage] of Object.entries(PRACTICE.stages)) {
    const text = `${stage.title} ${stage.line}`
    assert.match(text, /practice|example|nothing is sent/i, name)
  }
  // the only stage that shows the real words says at once that it is not real
  assert.match(panel(s).title, HELPING)
  assert.match(panel(s).line, /only an example.*No one is coming/)
})

test('a voice attempt in practice still shows the claps', () => {
  const s = run({ type: 'practice', on: true }, state('collecting_claps'))
  assert.match(panel(s).title, /Clap heard/)
})

test('timeline sentences say practice', () => {
  assert.equal(eventSentence({ kind: 'activation', data: { practice: true } }), 'Practice: countdown started')
  assert.equal(eventSentence({ kind: 'activation', data: { practice: true, over: true } }), 'Practice: nothing was sent')
  assert.match(eventSentence({ kind: 'cancelled', data: { practice: true } }), /^Practice/)
})
