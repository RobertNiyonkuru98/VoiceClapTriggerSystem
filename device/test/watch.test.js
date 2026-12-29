import test from 'node:test'
import assert from 'node:assert/strict'
import { initialState, reduce } from '../src/lib/reducer.js'
import { msg } from '../src/lib/protocol.js'
import { alertText } from '../src/lib/alertText.js'
import { watchPanel, noticeText } from '../src/lib/watchText.js'

const frame = (over = {}) => ({
  type: 'watch', state: 'armed', mode: 'sleeping', silent: false, seconds_left: null, door: 'closed',
  simulated: true, pin: false, notice: null, entry_seconds: 30, exit_seconds: 45, ...over,
})

test('a device without a watch shows none', () => {
  assert.equal(initialState.watch, null)
})

test('watch frames are read, and odd values are not trusted', () => {
  const s = reduce(initialState, frame({ state: 'entry', seconds_left: 12, pin: true }))
  assert.deepEqual([s.watch.state, s.watch.secondsLeft, s.watch.pin], ['entry', 12, true])
  const odd = reduce(initialState, frame({ state: 'party', mode: 'x', door: 'ajar' })).watch
  assert.deepEqual([odd.state, odd.mode, odd.door], ['off', null, 'fault'])
})

test('a refused command is shown until the watch changes', () => {
  let s = reduce(initialState, frame({ pin: true }))
  s = reduce(s, { type: 'watch_result', ok: false, error: 'Wrong PIN.' })
  s = reduce(s, frame({ pin: true, door: 'open' }))
  assert.equal(s.watchError, 'Wrong PIN.')
  assert.equal(reduce(s, frame({ state: 'off', pin: true })).watchError, null)
})

test('never "watching" while the door cannot be watched', () => {
  const panel = (over) => watchPanel(reduce(initialState, frame(over)).watch)
  assert.equal(panel().title, 'Watching: Sleeping')
  assert.equal(panel({ mode: 'away' }).title, 'Watching: Away')
  assert.equal(panel({ door: 'fault' }).title, 'Door not watched')
  assert.match(panel({ door: 'open' }).line, /unplugged/)
  assert.equal(panel({ state: 'off', mode: null }).title, 'Watch is off')
  assert.equal(noticeText('interrupted'), 'The device restarted during the door warning. No alert was sent.')
})

test('a door alert says it was the door', () => {
  const s = reduce(initialState, { type: 'alert', status: 'sent', event_id: 3, source: 'door' })
  assert.match(alertText(s.alert).line, /^Door opened while watched\./)
  const person = reduce(initialState, { type: 'alert', status: 'sent', event_id: 4 })
  assert.doesNotMatch(alertText(person.alert).line, /Door/)
})

test('frames to the engine', () => {
  assert.deepEqual(msg.watchArm('away'), { type: 'watch_arm', mode: 'away' })
  assert.deepEqual(msg.watchArm('sleeping', true), { type: 'watch_arm', mode: 'sleeping', silent: true })
  assert.deepEqual(msg.watchDisarm(), { type: 'watch_disarm' })
  assert.deepEqual(msg.watchPin('', '1234'), { type: 'watch_pin', pin: '', old: '1234' })
})
