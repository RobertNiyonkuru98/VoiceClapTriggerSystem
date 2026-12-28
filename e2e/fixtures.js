// The people and devices of a scenario. Elements are found by role and visible
// text only, so a restyle does not break the tests (strings: docs/TESTING.md).
import { test as base, expect } from '@playwright/test'
import { API, APP, DEVICE, DEVICE_WS } from './stack.js'

const PASSWORDS = { police: 'police123', fire: 'fire123', health: 'health123' }

async function login(username, password) {
  const r = await fetch(`${API}/api/auth/login`, { method: 'POST', body: new URLSearchParams({ username, password }) })
  if (!r.ok) throw new Error(`login ${username}: ${r.status}`)
  return (await r.json()).access_token
}

export async function incidents() {
  const token = await login('admin', 'admin123')
  const r = await fetch(`${API}/api/events?limit=500`, { headers: { Authorization: `Bearer ${token}` } })
  return r.json()
}

/** The id of the alert raised after the ones in `before`. */
export async function newIncident(before) {
  let found
  await expect
    .poll(async () => (found = (await incidents()).find((e) => !before.some((b) => b.id === e.id) && e.outcome === 'activated')))
    .toBeTruthy()
  return found.id
}

export async function closeAsFalseAlarm(id, username = 'admin', password = 'admin123') {
  const token = await login(username, password)
  await fetch(`${API}/api/events/${id}/status`, {
    method: 'PATCH',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ status: 'false_alarm' }),
  })
}

// A test that failed half way must not leak a countdown or an open incident into the next.
async function reset() {
  const node = new WebSocket(DEVICE_WS)
  await new Promise((ok, fail) => {
    node.onopen = ok
    node.onerror = fail
  })
  node.send(JSON.stringify({ type: 'cancel' }))
  node.close()
  for (const e of await incidents()) {
    if (e.outcome === 'activated' || e.outcome === 'acknowledged') await closeAsFalseAlarm(e.id)
  }
}

/** Speak to the node as the microphone would: keyword, claps, then a word or silence. */
async function voiceAlert({ claps, word }) {
  const node = new WebSocket(DEVICE_WS)
  const frames = []
  node.onmessage = (m) => frames.push(JSON.parse(m.data))
  await new Promise((ok, fail) => {
    node.onopen = ok
    node.onerror = fail
  })
  const send = (frame) => node.send(JSON.stringify(frame))
  const state = (name) => expect.poll(() => frames.some((f) => f.type === 'state' && f.state === name), name).toBe(true)
  send({ type: 'inject_keyword', phrase: 'help' })
  await state('collecting_claps')
  send({ type: 'inject_claps', count: claps })
  await state('waiting_modifier')
  send({ type: 'inject_modifier', phrase: word })
  await state('countdown')
  node.close()
}

export const test = base.extend({
  // Opens a page in its own browser session; internet requests (map tiles) are blocked.
  open: async ({ browser }, use) => {
    await reset()
    const contexts = []
    await use(async (url) => {
      const context = await browser.newContext()
      contexts.push(context)
      await context.route(/^https?:\/\/(?!127\.0\.0\.1)/, (route) => route.abort())
      // whether the alarm sound is playing
      await context.addInitScript(() => {
        const { play, pause } = HTMLMediaElement.prototype
        HTMLMediaElement.prototype.play = function () {
          window.__ringing = true
          return play.call(this)
        }
        HTMLMediaElement.prototype.pause = function () {
          window.__ringing = false
          return pause.call(this)
        }
      })
      const page = await context.newPage()
      await page.goto(url)
      return page
    })
    for (const c of contexts) await c.close()
  },

  device: async ({ open }, use) => {
    const page = await open(`${DEVICE}/?ws=${encodeURIComponent(DEVICE_WS)}`)
    await expect(helpButton(page)).toBeVisible()
    await use(page)
  },

  responder: async ({ open }, use) => {
    await use(async (service) => {
      const page = await open(`${APP}/login`)
      await page.locator('input[type=text]').fill(`responder_${service}`)
      await page.locator('input[type=password]').fill(PASSWORDS[service])
      await page.getByRole('button', { name: /sign in/i }).click()
      // the live feed is connected and has nothing open
      await expect(page.getByText('No active incidents')).toBeVisible()
      await expect(page.getByText('Live', { exact: true })).toBeVisible()
      return page
    })
  },

  voiceAlert: async ({}, use) => use(voiceAlert),
})

export const helpButton = (page) => page.getByRole('button', { name: /^HELP/ })
export const accept = (page) => page.getByRole('button', { name: 'Accept incident' })
export const ringing = (page) => page.evaluate(() => window.__ringing === true)
export { expect }
