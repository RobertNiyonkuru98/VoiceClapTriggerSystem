// Live listening, end to end: who receives the home's audio, and who does not.
import { test, expect, helpButton, accept, newIncident, incidents, closeAsFalseAlarm } from '../fixtures.js'
import { API, APP, DEVICE_WS } from '../stack.js'

const WS = API.replace('http', 'ws')

async function token(username, password) {
  const r = await fetch(`${API}/api/auth/login`, { method: 'POST', body: new URLSearchParams({ username, password }) })
  return (await r.json()).access_token
}

/** Count the audio frames (and their loudest sample) that reach a page's sockets. */
function hear(page) {
  const heard = { frames: 0, peak: 0 }
  page.on('websocket', (ws) =>
    ws.on('framereceived', ({ payload }) => {
      if (typeof payload === 'string') return
      heard.frames += 1
      for (let i = 0; i + 1 < payload.length; i += 2) heard.peak = Math.max(heard.peak, payload.readInt16LE(i))
    }),
  )
  return heard
}

/** Try to listen with a token, from the web app's own origin. */
const attempt = (page, jwt, eventId) =>
  page.evaluate(
    ([url, jwt, eventId]) =>
      new Promise((done) => {
        const ws = new WebSocket(url)
        const got = { audio: 0, reason: null }
        ws.onopen = () => ws.send(JSON.stringify({ type: 'auth', token: jwt, event_id: eventId }))
        ws.onmessage = (m) => {
          if (typeof m.data !== 'string') got.audio += 1
          else if (JSON.parse(m.data).type === 'end') got.reason = JSON.parse(m.data).reason
        }
        ws.onclose = () => done(got)
        setTimeout(() => ws.close(), 3000)
      }),
    [`${WS}/ws/listen/responder`, jwt, eventId],
  )

function node(type) {
  return new Promise((done, fail) => {
    const ws = new WebSocket(DEVICE_WS)
    ws.onopen = () => {
      ws.send(JSON.stringify({ type }))
      setTimeout(() => (ws.close(), done()), 300)
    }
    ws.onerror = fail
  })
}

const sign = (page) => page.getByText('A responder can hear you', { exact: true })
const listenButton = (page) => page.getByRole('button', { name: 'Listen', exact: true })

async function allow(device, on) {
  await device.getByRole('button', { name: 'Settings', exact: true }).click()
  const toggle = device.getByRole('button', { name: /^Listening allowed/ })
  if ((await toggle.getAttribute('aria-pressed')) !== String(on)) await toggle.click()
  await expect(toggle).toHaveAttribute('aria-pressed', String(on))
  await device.getByRole('button', { name: 'Home', exact: true }).click()
}

/** Audio stops: nothing new over a second and a half. */
async function silent(page, heard) {
  await page.waitForTimeout(500)
  const before = heard.frames
  await page.waitForTimeout(1500)
  expect(heard.frames).toBe(before)
}

async function alertAccepted(device, police) {
  const before = await incidents()
  await device.getByRole('button', { name: 'Home', exact: true }).click()
  await helpButton(device).click()
  const id = await newIncident(before)
  await accept(police).click()
  await expect(device.getByText(/police responder accepted/i).first()).toBeVisible()
  return id
}

async function startListening(police, device, heard) {
  const before = heard.frames
  await listenButton(police).click()
  await expect(sign(device)).toBeVisible()
  await expect(police.getByText(/^Listening to the home/)).toBeVisible()
  await expect.poll(() => heard.frames - before, 'audio reaches the accepting responder').toBeGreaterThan(10)
}

test.afterEach(async () => {
  await node('stop') // the fake microphone
})

test('live listening: opt-in at home, the accepting responder only, and every way to stop', async ({ device, responder }) => {
  test.setTimeout(240_000)
  const admin = await token('admin', 'admin123')
  await fetch(`${API}/api/admin/users`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${admin}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: 'police_two', password: 'police-two-1', role: 'police_responder' }),
  })
  const others = {
    admin,
    police_two: await token('police_two', 'police-two-1'),
    fire: await token('responder_fire', 'fire123'),
    health: await token('responder_health', 'health123'),
  }
  const police = await responder('police')
  const fire = await responder('fire')
  const heard = hear(police)
  const fireHeard = hear(fire)
  await node('start')

  // off by default: an accepted alert offers nothing and a direct request gets nothing
  await device.getByRole('button', { name: 'Settings', exact: true }).click()
  await expect(device.getByRole('button', { name: 'Listening allowed: off' })).toBeVisible()
  let id = await alertAccepted(device, police)
  await police.waitForTimeout(7000)
  await expect(listenButton(police)).toHaveCount(0)
  const mine = await police.evaluate(() => localStorage.getItem('token'))
  expect(await attempt(police, mine, id)).toEqual({ audio: 0, reason: 'not_available' })
  await expect(sign(device)).toHaveCount(0)

  // the household turns it on; still nothing until the responder clicks Listen
  await allow(device, true)
  await expect(listenButton(police)).toBeVisible()
  await police.waitForTimeout(2000)
  expect(heard.frames).toBe(0)
  await expect(sign(device)).toHaveCount(0)

  await device.setViewportSize({ width: 1024, height: 600 })
  await startListening(police, device, heard)
  expect(heard.peak).toBeGreaterThan(3000) // the fake microphone's tone
  // the sign is on every screen of the home device
  await device.getByRole('button', { name: 'Timeline', exact: true }).click()
  await expect(sign(device)).toBeVisible()

  // nobody else, while it is running
  for (const [name, jwt] of Object.entries(others)) {
    expect(await attempt(police, jwt, id), name).toEqual({ audio: 0, reason: 'not_allowed' })
  }
  expect(fireHeard.frames).toBe(0)
  await expect(listenButton(fire)).toHaveCount(0)

  // the responder stops
  await police.getByRole('button', { name: 'Stop listening', exact: true }).click()
  await expect(sign(device)).toHaveCount(0)
  await silent(police, heard)

  // the household turns the setting off
  await startListening(police, device, heard)
  await allow(device, false)
  await expect(sign(device)).toHaveCount(0)
  await expect(police.getByText('The household turned listening off.')).toBeVisible()
  await silent(police, heard)
  await allow(device, true)

  // the responder leaves the page
  await startListening(police, device, heard)
  await police.getByRole('link', { name: /history/i }).click()
  await expect(sign(device)).toHaveCount(0)
  await silent(police, heard)
  await police.goto(`${APP}/responder`)
  await police.getByText(new RegExp(`#${id}\\b`)).first().click()

  // the household presses the big button: final for this alert
  await startListening(police, device, heard)
  await device.getByRole('button', { name: 'Stop listening to me' }).click()
  await expect(sign(device)).toHaveCount(0)
  await expect(police.getByText('The household stopped listening.')).toBeVisible()
  await silent(police, heard)
  await police.waitForTimeout(5000)
  await expect(listenButton(police)).toHaveCount(0)
  expect((await attempt(police, mine, id)).audio).toBe(0)
  await closeAsFalseAlarm(id)

  // the incident closes
  id = await alertAccepted(device, police)
  await startListening(police, device, heard)
  await closeAsFalseAlarm(id)
  await expect(sign(device)).toHaveCount(0)
  await silent(police, heard)

  // quiet mode
  id = await alertAccepted(device, police)
  await startListening(police, device, heard)
  await device.getByRole('button', { name: /quiet/i }).first().click()
  await expect(sign(device)).toHaveCount(0)
  await silent(police, heard)

  expect(fireHeard.frames).toBe(0)
  await closeAsFalseAlarm(id)
  await expect(device.getByText(/marked as a false alarm/i).first()).toBeVisible() // it returns to Home
  await allow(device, false)
})
