import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createHomeEngine, COUNTDOWN_S } from '../src/lib/engine.js'
import { createApi } from '../src/lib/api.js'
import { needsFallback, phoneInitial, phoneReduce } from '../src/lib/state.js'

// A clock, a fake server and a fake phone. Nothing here opens a dialler or sends anything.
function setup({ saved = {}, server = {} } = {}) {
  let time = 1_000_000
  let jobs = []
  let nextId = 0
  const timers = {
    setTimeout: (fn, ms) => {
      const id = ++nextId
      jobs.push({ id, at: time + ms, fn })
      return id
    },
    clearTimeout: (id) => {
      jobs = jobs.filter((j) => j.id !== id)
    },
  }
  const flushPromises = () => new Promise((r) => setImmediate(r))
  async function advance(ms) {
    const end = time + ms
    await flushPromises()
    for (;;) {
      const job = jobs.filter((j) => j.at <= end).sort((a, b) => a.at - b.at || a.id - b.id)[0]
      if (!job) break
      jobs = jobs.filter((j) => j !== job)
      time = job.at
      job.fn()
      await flushPromises()
    }
    time = end
  }

  const srv = { dispatch: 200, alert: { status: 'sent', answers: null }, alertCode: 200, heartbeat: 200, falseAlarm: 200, ...server }
  const calls = []
  const request = async ({ method, url, data, headers }) => {
    const path = url.replace('http://test', '')
    calls.push({ method, path, data, headers })
    if (path === '/api/dispatch') {
      if (srv.dispatch === 0) throw new Error('offline')
      return { status: srv.dispatch, data: { id: 7 } }
    }
    if (path === '/api/devices/heartbeat') return { status: srv.heartbeat, data: {} }
    if (path === '/api/devices/me') return { status: 200, data: { household_name: 'Test Home' } }
    if (path.endsWith('/false-alarm')) return { status: srv.falseAlarm, data: { status: 'false_alarm' } }
    if (path.endsWith('/answers')) return { status: 200, data: {} }
    return { status: srv.alertCode, data: { id: 7, ...srv.alert } }
  }

  const disk = structuredClone(saved)
  const said = []
  let state = phoneInitial
  const frames = []
  const engine = createHomeEngine({
    api: createApi({ request, base: 'http://test/', getToken: () => 'dev_secret_1' }),
    store: {
      get: async (k) => structuredClone(disk[k] ?? null),
      set: async (k, v) => {
        disk[k] = structuredClone(v)
      },
    },
    say: (t) => said.push(t),
    hush: () => {},
    emit: (f) => {
      frames.push(f)
      state = phoneReduce(state, f)
    },
    now: () => time,
    timers,
    newId: () => `id-${++nextId}`,
  })
  const sent = (outcome = 'activated') => calls.filter((c) => c.path === '/api/dispatch' && c.data.outcome === outcome)
  return { engine, srv, calls, disk, said, frames, advance, sent, get state() { return state } }
}

const press = async (t, service) => {
  await t.engine.start()
  t.engine.press(service)
  await t.advance(COUNTDOWN_S * 1000 + 300)
}
const neverClaimsHelp = (t) => assert.ok(![...t.said].some((l) => /help is (coming|on the way)/i.test(l)))

test('countdown can be cancelled and nothing is raised', async () => {
  const t = setup()
  await t.engine.start()
  t.engine.press('police')
  assert.equal(t.state.engine.state, 'countdown')
  assert.equal(t.state.engine.service, 'police')
  await t.advance(4000)
  t.engine.send({ type: 'cancel' })
  await t.advance(20000)
  assert.equal(t.sent().length, 0)
  assert.equal(t.sent('cancelled').length, 1)
  assert.equal(t.state.alert.status, 'cancelled')
})

test('a delivered alert says received, not that help is coming', async () => {
  const t = setup()
  await press(t)
  assert.equal(t.sent().length, 1)
  assert.equal(t.sent()[0].data.category, 'danger')
  assert.equal(t.sent()[0].data.device_id, 'dev_secret_1')
  assert.equal(t.state.alert.status, 'sent')
  neverClaimsHelp(t)
  t.srv.alert = { status: 'accepted', responder_unit: 'Police', answers: null }
  await t.advance(3000)
  assert.equal(t.state.alert.status, 'accepted')
  assert.ok(t.said.includes('A Police responder accepted. Help is on the way.'))
})

test('the token is never written into the saved queue or alert', async () => {
  const t = setup({ server: { dispatch: 0 } })
  await press(t, 'fire')
  assert.equal(t.disk.queue.length, 1)
  assert.ok(!JSON.stringify(t.disk).includes('dev_secret_1'))
})

test('offline: kept, warned, retried with the same id, then delivered once', async () => {
  const t = setup({ server: { dispatch: 0 } })
  await press(t, 'health')
  assert.equal(t.state.alert.status, 'queued')
  assert.equal(t.state.spool, 1)
  assert.ok(needsFallback(t.state))
  neverClaimsHelp(t)
  await t.advance(30000)
  t.srv.dispatch = 200
  await t.advance(15000)
  assert.equal(t.state.alert.status, 'sent')
  assert.equal(t.state.spool, 0)
  assert.equal(t.disk.queue.length, 0)
  assert.equal(new Set(t.sent().map((c) => c.data.client_event_id)).size, 1)
  const count = t.sent().length
  await t.advance(60000)
  assert.equal(t.sent().length, count)
})

test('a saved alert is sent after the app is opened again', async () => {
  const first = setup({ server: { dispatch: 503 } })
  await press(first, 'police')
  first.engine.dispose()
  const t = setup({ saved: first.disk })
  await t.engine.start()
  await t.advance(100)
  assert.equal(t.sent().length, 1)
  assert.equal(t.state.alert.status, 'sent')
})

test('a wrong code keeps the alert; an impossible payload is dropped', async () => {
  const t = setup({ server: { dispatch: 401 } })
  await press(t)
  assert.equal(t.state.alert.status, 'queued')
  assert.equal(t.state.phone.rejected, true)
  const u = setup({ server: { dispatch: 422 } })
  await press(u)
  assert.equal(u.state.alert.status, 'failed')
  assert.equal(u.state.spool, 0)
})

test('an older server: no status updates, said plainly', async () => {
  const t = setup({ server: { alertCode: 404 } })
  await press(t)
  await t.advance(10000)
  assert.equal(t.state.alert.status, 'sent')
  assert.equal(t.state.phone.noUpdates, true)
  assert.equal(t.calls.filter((c) => c.path === '/api/devices/alerts/7').length, 1)
})

test('questions: named service is sent, "hurt" is asked twice then left', async () => {
  const t = setup({ server: { alert: { status: 'sent', answers: {} } } })
  await press(t, 'police')
  await t.advance(3000)
  assert.equal(t.state.question.q, 'hurt')
  const answers = () => t.calls.filter((c) => c.path.endsWith('/answers')).map((c) => c.data)
  assert.deepEqual(answers(), [{ question: 'situation', answer: 'danger' }])
  await t.advance(21000)
  assert.equal(t.state.question, null)
  assert.deepEqual(answers()[1], { question: 'hurt', answer: 'no_answer' })
  assert.equal(t.said.filter((l) => l === 'Is anyone hurt?').length, 2)
})

test('false alarm, and who is coming is said once', async () => {
  const people = { told: 2, simulated: true, going: [{ id: 1, name: 'Aline', kind: 'trusted' }] }
  const t = setup({ server: { alert: { status: 'sent', answers: null, people } } })
  await press(t)
  await t.advance(9000)
  assert.equal(t.said.filter((l) => l.startsWith('Aline says they are coming')).length, 1)
  assert.equal(t.state.alert.people.going[0].name, 'Aline')
  t.engine.send({ type: 'false_alarm' })
  await t.advance(100)
  assert.equal(t.state.alert.status, 'false_alarm')
})

test('quiet stops the voice for this alert only', async () => {
  const t = setup()
  await press(t)
  t.engine.send({ type: 'quiet', on: true })
  const before = t.said.length
  t.srv.alert = { status: 'accepted', responder_unit: 'Fire', answers: null }
  await t.advance(3000)
  assert.equal(t.said.length, before)
  t.engine.press()
  assert.equal(t.state.quiet, true)
  await t.advance(COUNTDOWN_S * 1000 + 300)
  assert.equal(t.state.quiet, false)
})

test('heartbeat every minute; server loss and low battery are shown', async () => {
  const t = setup()
  await t.engine.start()
  await t.advance(125000)
  assert.equal(t.calls.filter((c) => c.path === '/api/devices/heartbeat').length, 3)
  assert.equal(t.state.link.household, 'Test Home')
  t.srv.heartbeat = 0
  await t.advance(60000)
  assert.equal(t.state.phone.server, 'down')
  assert.ok(needsFallback(t.state))
  t.engine.setBattery({ level: 0.1, charging: false })
  t.engine.setBattery({ level: 0.09, charging: false })
  assert.equal(t.said.filter((l) => l.startsWith('Battery low')).length, 1)
  t.engine.setBattery({ level: 0.09, charging: true })
  assert.equal(t.state.phone.batteryLow, false)
})

test('unlinking forgets everything that was saved', async () => {
  const t = setup({ server: { dispatch: 0 } })
  await press(t)
  await t.engine.forget()
  assert.deepEqual([t.disk.queue, t.disk.alert, t.disk.household], [null, null, null])
  const count = t.sent().length
  await t.advance(60000)
  assert.equal(t.sent().length, count)
})

test('a voice alert: same countdown, the engine’s fields, and only a said word counts as named', async () => {
  const t = setup()
  await t.engine.start()
  t.engine.voiceAlert({ clapCount: 3, category: 'fire', word: null, named: false })
  assert.equal(t.state.engine.state, 'countdown')
  assert.ok(t.engine.counting())
  await t.advance(COUNTDOWN_S * 1000 + 200)
  const [call] = t.sent()
  assert.equal(call.data.keyword, 'help')
  assert.equal(call.data.clap_count, 3)
  assert.equal(call.data.category, 'fire')
  assert.equal(call.data.modifier_phrase, null)
  assert.equal(t.state.alert.service, 'fire')
  assert.equal(t.disk.alert.named, null)

  const c = setup()
  await c.engine.start()
  c.engine.voiceAlert({ clapCount: 2, category: 'danger', word: 'police', named: true })
  assert.equal(c.state.engine.service, 'police')
  c.engine.cancel()
  await c.advance(COUNTDOWN_S * 1000 + 200)
  assert.equal(c.sent().length, 0)
  assert.equal(c.sent('cancelled')[0].data.modifier_phrase, 'police')
})
