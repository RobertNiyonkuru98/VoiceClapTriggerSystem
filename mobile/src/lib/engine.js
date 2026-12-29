// The home device's behaviour on a phone: countdown, send, keep and retry, follow the alert,
// ask the two questions, heartbeat. It speaks the same frames as the Python node's UI bridge,
// so device/'s reducer and screens are reused unchanged. No Capacitor, no DOM: unit-tested.
// The rules mirror mteas/followup.py, mteas/conversation.py and pi/node.py.
import { QUESTIONS, alertText, helpersText } from '../../../device/src/lib/alertText.js'
import { SERVICES, SERVICE_NAMES } from '../../../device/src/lib/services.js'
import { WARN_BATTERY, WARN_OFFLINE, countdownLine } from './lines.js'

export const COUNTDOWN_S = 10
export const POLL_MS = 3000
export const SLOW_POLL_MS = 30000
export const FOLLOW_MS = 15 * 60 * 1000
export const FORGET_MS = 12 * 60 * 60 * 1000
export const HEARTBEAT_MS = 60000
export const ANSWER_MS = 10000
export const LOW_BATTERY = 0.2

const FINAL = ['resolved', 'false_alarm', 'failed']
const FOLLOWED = ['sent', 'accepted', 'escalated']
const SITUATION = { fire: 'fire', health: 'medical', police: 'danger' }
const NEVER = [400, 422] // the server will never accept this payload
const ok = (status) => status >= 200 && status < 300
const retryable = (status) => status === 0 || status === 429 || status >= 500

export function createHomeEngine({ api, store, say, hush, emit, now = Date.now, timers = globalThis, newId }) {
  const after = (ms, fn) => timers.setTimeout(fn, ms)
  const stop = (t) => t && timers.clearTimeout(t)
  const uid = newId || (() => globalThis.crypto.randomUUID())

  let countdown = null // { service, named, voice, deadline, spoken }
  let queue = [] // alerts the server has not taken yet, oldest first
  let current = null // the alert on screen
  let quiet = false
  let household = null
  let flushing = false
  let again = false
  let attempt = 0
  let talk = null // { id, todo, q, tries, timer }
  const talked = new Set()
  const heardGoing = new Set()
  const tm = {}
  let battery = false
  let online = true
  let disposed = false

  const speak = (text, interrupt = true) => {
    if (!quiet && text && !disposed) say(text, interrupt)
  }
  const save = async (key, value) => {
    try {
      await store.set(key, value)
    } catch {
      // the alert must still be sent when the phone can not write
    }
  }
  const saveQueue = () => save('queue', queue)
  const saveCurrent = () => save('alert', current)

  // ── frames ───────────────────────────────────────────────────────────────
  const secondsLeft = () => Math.max(0, Math.ceil((countdown.deadline - now()) / 1000))

  function emitState() {
    emit({
      type: 'state',
      state: countdown ? 'countdown' : 'idle',
      countdown: countdown ? secondsLeft() : null,
      countdown_total: countdown ? COUNTDOWN_S : null,
      ...(countdown?.service ? { service: countdown.service } : {}),
    })
  }
  const alertFrame = (a) => ({
    type: 'alert',
    status: a.status,
    event_id: a.event_id,
    unit: a.unit,
    service: a.service,
    people: a.people,
    ...(a.byOthers ? { by_others: true } : {}),
  })
  function publish(extra = {}) {
    emit(current ? { ...alertFrame(current), ...extra } : { type: 'ui/close_alert' })
    emit({ type: 'phone', patch: { noUpdates: !!current?.noUpdates, savedAt: current?.createdAt ?? null } })
  }
  const emitSpool = () => emit({ type: 'spool', count: queue.length })

  function setStatus(status, fields = {}) {
    Object.assign(current, fields, { status })
    if (FINAL.includes(status)) {
      endTalk()
      setQuiet(false)
    }
    speak(alertText(alertFrame(current))?.line)
    publish()
    saveCurrent()
  }

  // ── countdown ────────────────────────────────────────────────────────────
  function press(service) {
    const s = SERVICES.includes(service) ? service : null
    begin({ service: s, named: s })
  }

  // the word and claps were accepted (lib/voice.js): the same countdown as a button
  function voiceAlert({ clapCount, category, word, named }) {
    const s = category === 'danger' ? 'police' : category
    const service = SERVICES.includes(s) ? s : null
    begin({ service, named: named ? service : null, voice: { clapCount, category, word } })
  }

  function begin(what) {
    if (countdown || disposed) return
    const s = what.service
    countdown = { ...what, deadline: now() + COUNTDOWN_S * 1000, spoken: COUNTDOWN_S }
    stop(talk?.timer)
    stop(tm.restore)
    emitState()
    speak(countdownLine(COUNTDOWN_S, s ? SERVICE_NAMES[s] : 'general'))
    tm.tick = after(200, tick)
  }

  // Counts against the clock, not ticks: if the phone slept, the alert goes out on waking.
  function tick() {
    stop(tm.tick)
    if (!countdown) return
    const left = secondsLeft()
    if (left <= 0) {
      fire()
      return
    }
    if (left !== countdown.spoken) {
      countdown.spoken = left
      emitState()
      if ([5, 3, 2, 1].includes(left)) speak(String(left))
    }
    tm.tick = after(200, tick)
  }

  const payloadFor = ({ service, voice }, outcome) => ({
    keyword: voice ? 'help' : 'button',
    clap_count: voice?.clapCount ?? 0,
    category: voice ? voice.category : service || 'danger',
    modifier_phrase: voice?.word ?? null,
    outcome,
    timestamp: new Date(now()).toISOString(),
    client_event_id: uid(),
  })

  function cancel() {
    if (!countdown) return
    const record = payloadFor(countdown, 'cancelled')
    countdown = null
    stop(tm.tick)
    emitState()
    api.dispatch(record) // a record only: never kept or retried
    const open = !!current && !FINAL.includes(current.status)
    emit({ type: 'alert', status: 'cancelled', event_id: null, unit: null, ...(open ? { earlier_open: true } : {}) })
    speak(alertText({ status: 'cancelled', earlierOpen: open }).line)
    if (open) {
      tm.restore = after(3000, () => {
        publish()
        if (talk?.q) askAloud()
      })
    }
  }

  const newAlert = (key, service, createdAt, named = service) => ({
    named,
    key,
    status: 'sending',
    event_id: null,
    unit: null,
    service,
    people: null,
    createdAt,
    since: null,
  })

  function fire() {
    const { service, named } = countdown
    const payload = payloadFor(countdown, 'activated')
    countdown = null
    stop(tm.tick)
    stop(tm.poll)
    emitState()
    endTalk()
    setQuiet(false)
    queue.push({ payload, service, named, createdAt: now() })
    current = newAlert(payload.client_event_id, service, now(), named)
    heardGoing.clear()
    emitSpool()
    speak(alertText({ status: 'sending' }).line)
    publish()
    // on disk first, so closing the app can not lose it
    saveQueue()
      .then(saveCurrent)
      .then(() => flush())
  }

  // ── send, keep, retry ────────────────────────────────────────────────────
  async function flush() {
    stop(tm.retry)
    if (disposed) return
    if (flushing) {
      again = true
      return
    }
    flushing = true
    const tried = new Set()
    let failed = false
    for (;;) {
      // newest first: the alert the person is waiting for must not sit behind an old one
      const item = [...queue].reverse().find((i) => !tried.has(i))
      if (!item) break
      tried.add(item)
      const r = await api.dispatch(item.payload)
      if (disposed || !queue.includes(item)) break
      const mine = current?.key === item.payload.client_event_id
      if (ok(r.status)) {
        queue = queue.filter((i) => i !== item)
        await saveQueue()
        delivered(item, r.data?.id)
      } else if (NEVER.includes(r.status)) {
        queue = queue.filter((i) => i !== item)
        await saveQueue()
        if (mine) setStatus('failed')
      } else {
        failed = true
        if (r.status === 401) emit({ type: 'phone', patch: { rejected: true } })
        if (mine && current.status !== 'queued') setStatus('queued')
      }
    }
    flushing = false
    emitSpool()
    if (again) {
      again = false
      flush()
    } else if (failed) tm.retry = after(Math.min(15000, 2000 * 2 ** attempt++), flush)
    else attempt = 0
  }

  function delivered(item, id) {
    const key = item.payload.client_event_id
    // a saved alert whose card was closed comes back: a responder may answer it now
    if (!current) current = newAlert(key, item.service, item.createdAt, item.named)
    if (current.key !== key) return
    if (!Number.isInteger(id)) {
      setStatus('sent', { noUpdates: true })
      return
    }
    setStatus('sent', { event_id: id, since: now() })
    follow()
  }

  // ── follow the alert ─────────────────────────────────────────────────────
  const following = (a) => !!a && a === current && a.event_id !== null && !a.noUpdates && FOLLOWED.includes(a.status)

  function follow(delay = POLL_MS) {
    stop(tm.poll)
    const a = current
    if (!following(a)) return
    tm.poll = after(delay, async () => {
      const r = await api.alertStatus(a.event_id)
      if (a !== current || disposed) return
      if (ok(r.status) && r.data) apply(r.data)
      else if (r.status === 404) {
        // an older server: it takes alerts but can not say what happened to them
        a.noUpdates = true
        publish()
        saveCurrent()
      }
      follow(now() - a.since < FOLLOW_MS ? POLL_MS : SLOW_POLL_MS)
    })
  }

  function apply(data) {
    const a = current
    applyPeople(data.people)
    const s = data.status
    if (s === 'accepted' && a.status !== 'accepted') {
      setStatus('accepted', { unit: typeof data.responder_unit === 'string' ? data.responder_unit : null })
    } else if (s === 'resolved' || s === 'cancelled') {
      setStatus('resolved')
    } else if (s === 'false_alarm') {
      setStatus('false_alarm', { byOthers: !a.marking })
    } else if (s === 'sent' && data.escalated === true && a.status === 'sent') {
      setStatus('escalated')
    }
    if (FOLLOWED.includes(a.status)) startTalk(a, data.answers)
  }

  function applyPeople(people) {
    if (!people || typeof people !== 'object' || JSON.stringify(people) === JSON.stringify(current.people)) return
    current.people = people
    for (const p of Array.isArray(people.going) ? people.going : []) {
      if (!p?.name || heardGoing.has(p.id)) continue
      heardGoing.add(p.id)
      const who = helpersText.kind[p.kind] || helpersText.kind.trusted
      speak(`${helpersText.going(p.name)} ${who}. ${helpersText.unofficial}`, false)
    }
    publish()
    saveCurrent()
  }

  async function falseAlarm() {
    const a = current
    if (!a || a.event_id === null || !FOLLOWED.includes(a.status) || a.marking) return
    a.marking = true
    const r = await api.falseAlarm(a.event_id)
    a.marking = false
    if (a !== current || FINAL.includes(a.status)) return
    if (ok(r.status) && r.data?.status === 'false_alarm') {
      stop(tm.poll)
      setStatus('false_alarm', { byOthers: false })
    } else {
      speak('Could not mark it. Your alert is still open.', false)
      publish({ false_alarm_failed: true })
    }
  }

  function dismiss() {
    stop(tm.poll)
    endTalk()
    setQuiet(false)
    current = null
    publish()
    saveCurrent()
  }

  // ── the two questions (buttons only) ─────────────────────────────────────
  const emitQuestion = () => emit({ type: 'question', q: talk?.q ?? null, event_id: talk?.id ?? null })

  function startTalk(a, answers) {
    // no `answers` = a server that can not store them: ask nothing
    if (countdown || talked.has(a.event_id) || !answers || typeof answers !== 'object') return
    talked.add(a.event_id)
    const missing = (q) => !answers[q] || answers[q] === 'no_answer'
    // only what the person chose or said, not what the clap count implied
    const named = SITUATION[a.named === undefined ? a.service : a.named]
    if (named && missing('situation')) sendAnswer(a.event_id, 'situation', named)
    const todo = ['hurt', 'situation'].filter((q) => missing(q) && !(q === 'situation' && named))
    if (!todo.length) return
    talk = { id: a.event_id, todo, q: null, tries: 0 }
    nextQuestion()
  }

  function nextQuestion() {
    talk.q = talk.todo.shift() ?? null
    talk.tries = 0
    emitQuestion()
    if (talk.q) askAloud()
    else talk = null
  }

  // said twice, then dropped quietly
  function askAloud() {
    stop(talk.timer)
    talk.tries += 1
    speak(QUESTIONS[talk.q].line, false)
    talk.timer = after(ANSWER_MS, () => {
      if (talk.tries < 2) return askAloud()
      sendAnswer(talk.id, talk.q, 'no_answer')
      nextQuestion()
    })
  }

  function answer(q, value) {
    if (!talk || talk.q !== q || !QUESTIONS[q].answers.some((x) => x.value === value)) return
    stop(talk.timer)
    hush()
    sendAnswer(talk.id, q, value)
    nextQuestion()
  }

  function endTalk() {
    if (!talk) return
    stop(talk.timer)
    talk = null
    emitQuestion()
  }

  async function sendAnswer(id, q, value, tries = 0) {
    const r = await api.answer(id, q, value)
    if (!ok(r.status) && retryable(r.status) && tries < 3 && !disposed) {
      after(2000 * 2 ** tries, () => sendAnswer(id, q, value, tries + 1))
    }
  }

  // ── quiet, warnings, heartbeat ───────────────────────────────────────────
  function setQuiet(on) {
    if (quiet === on) return
    quiet = on
    if (on) hush()
    emit({ type: 'quiet', on })
  }

  function setBattery({ level, charging }) {
    const known = typeof level === 'number' && level >= 0
    const low = known && level <= LOW_BATTERY && !charging
    if (low && !battery) speak(WARN_BATTERY, false)
    battery = low
    emit({ type: 'phone', patch: { batteryLow: low, battery: known ? level : null } })
  }

  function setOnline(value) {
    const was = online
    online = !!value
    emit({ type: 'phone', patch: { online } })
    if (was && !online) speak(WARN_OFFLINE, false)
    if (!was && online) wake()
  }

  async function beat() {
    stop(tm.beat)
    const r = await api.heartbeat()
    if (disposed) return
    if (ok(r.status)) {
      emit({ type: 'phone', patch: { server: 'ok', lastHeard: now(), rejected: false } })
      const me = await api.me()
      if (disposed) return
      if (ok(me.status) && typeof me.data?.household_name === 'string') {
        household = me.data.household_name
        save('household', household)
      }
      emit({ type: 'link', status: 'linked', household })
    } else {
      emit({ type: 'phone', patch: { server: 'down', rejected: r.status === 401 } })
      emit({ type: 'link', status: 'offline', household })
    }
    stop(tm.beat)
    tm.beat = after(HEARTBEAT_MS, beat)
  }

  // back in the foreground, or the network came back: do not wait for the timers
  function wake() {
    if (countdown) tick()
    attempt = 0
    if (queue.length) flush()
    follow(0)
    beat()
  }

  async function start() {
    queue = (await store.get('queue')) || []
    household = await store.get('household')
    const saved = await store.get('alert')
    if (disposed) return
    if (saved && now() - saved.createdAt < FORGET_MS) current = saved
    const unsent = queue.at(-1)
    if (current) {
      const waiting = queue.some((i) => i.payload.client_event_id === current.key)
      if (waiting) current.status = 'queued'
      else if (current.status === 'sending' || current.status === 'queued') current = null
    }
    // an unsent alert is always shown, with its warning
    if (!current && unsent) {
      const { payload, service, createdAt, named } = unsent
      current = { ...newAlert(payload.client_event_id, service, createdAt, named), status: 'queued' }
    }
    emit({ type: 'link', status: 'connecting', household })
    emitState()
    emitSpool()
    if (current) {
      for (const p of current.people?.going || []) heardGoing.add(p.id)
      publish()
      follow(0)
    }
    if (queue.length) flush()
    beat()
  }

  function dispose() {
    disposed = true
    ;[tm.tick, tm.retry, tm.poll, tm.beat, tm.restore, talk?.timer].forEach(stop)
  }

  // unlinking forgets the household, including alerts that were never sent
  async function forget() {
    dispose()
    hush()
    queue = []
    current = null
    await Promise.all(['queue', 'alert', 'household'].map((k) => save(k, null)))
  }

  return {
    start,
    wake,
    dispose,
    forget,
    press,
    voiceAlert,
    counting: () => !!countdown,
    cancel,
    dismiss,
    setBattery,
    setOnline,
    // the frames device/'s components send (device/src/lib/protocol.js)
    send(frame) {
      if (frame.type === 'button') press(frame.service)
      else if (frame.type === 'cancel') cancel()
      else if (frame.type === 'false_alarm') falseAlarm()
      else if (frame.type === 'answer') answer(frame.q, frame.answer)
      else if (frame.type === 'quiet') setQuiet(frame.on)
      return true
    },
  }
}
