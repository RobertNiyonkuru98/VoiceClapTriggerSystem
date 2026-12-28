import { test, expect, helpButton, accept, ringing, incidents, newIncident, closeAsFalseAlarm } from '../fixtures.js'

const number = (id) => new RegExp(`#${id}\\b`)

test('HELP: police are alerted, accept and resolve; the device says so', async ({ device, responder }) => {
  const police = await responder('police')
  await helpButton(device).click()
  await expect(accept(police)).toBeVisible()
  await expect.poll(() => ringing(police)).toBe(true)
  await expect(device.getByText(/your alert was received/i).first()).toBeVisible()
  await expect(device.getByText(/help is (on the way|coming)/i)).toHaveCount(0)

  await accept(police).click()
  await expect(device.getByText(/police responder accepted\. help is on the way/i).first()).toBeVisible()
  await expect.poll(() => ringing(police)).toBe(false)

  for (const step of ['Unit en route', 'Arrived on scene', 'Scene secured']) {
    await police.getByRole('checkbox', { name: step }).check()
  }
  await police.getByRole('button', { name: 'Mark resolved' }).click()
  await police.getByRole('button', { name: 'Yes, resolve' }).click()
  await expect(police.getByText('No active incidents')).toBeVisible()
  await expect(device.getByText(/this alert is closed/i).first()).toBeVisible()
})

test('voice: "police" reaches police only; two claps and no word reaches health', async ({ responder, voiceAlert }) => {
  const police = await responder('police')
  const health = await responder('health')

  let before = await incidents()
  await voiceAlert({ claps: 2, word: 'police' })
  const policeId = await newIncident(before)
  await expect(police.getByText(number(policeId)).first()).toBeVisible()

  before = await incidents()
  await voiceAlert({ claps: 2, word: null })
  const healthId = await newIncident(before)
  await expect(health.getByText(number(healthId)).first()).toBeVisible()
  // health has heard the later alert, so the police one would be here by now
  await expect(health.getByText(number(policeId))).toHaveCount(0)
})

test('a one-touch service button alerts that service', async ({ device, responder }) => {
  const health = await responder('health')
  await device.getByRole('group', { name: 'Call a service' }).getByRole('button', { name: 'Health' }).click()
  await expect(accept(health)).toBeVisible()
  await accept(health).click()
  await expect(device.getByText(/health responder accepted\. help is on the way/i).first()).toBeVisible()
})

test('a fire answer on the device also brings in the fire service', async ({ device, responder }) => {
  const police = await responder('police')
  const fire = await responder('fire')
  await helpButton(device).click()
  await expect(accept(police)).toBeVisible()
  await expect(fire.getByText('No active incidents')).toBeVisible()

  await expect(device.getByText('Is anyone hurt?')).toBeVisible()
  await device.getByRole('button', { name: 'No', exact: true }).click()
  await expect(device.getByText(/what is happening/i)).toBeVisible()
  await device.getByRole('button', { name: 'Fire', exact: true }).click()

  await expect(accept(fire)).toBeVisible()
  await expect(police.getByText('Says: fire').first()).toBeVisible()
  await expect(accept(police)).toBeVisible() // police still has it
})

test('the alarm stops when another session accepts', async ({ device, responder }) => {
  const first = await responder('police')
  const second = await responder('police')
  await helpButton(device).click()
  for (const page of [first, second]) {
    await expect(accept(page)).toBeVisible()
    await expect.poll(() => ringing(page)).toBe(true)
  }
  await accept(first).click()
  await expect.poll(() => ringing(second)).toBe(false)
  await expect(accept(second)).toHaveCount(0)
})

test('a cancelled countdown raises no alert', async ({ device, responder }) => {
  const police = await responder('police')
  const before = await incidents()
  const added = async () => (await incidents()).filter((e) => !before.some((b) => b.id === e.id)).map((e) => e.outcome)

  await helpButton(device).click()
  await device.getByRole('button', { name: /^STOP/ }).click()
  await expect(device.getByText(/alert cancelled/i).first()).toBeVisible()
  await expect.poll(added).toEqual(['cancelled'])
  await expect(police.getByText('No active incidents')).toBeVisible()

  // A second, real alert outlasts the cancelled countdown: had that one still
  // been running, it would be listed beside this one.
  await helpButton(device).click()
  await expect(accept(police)).toBeVisible()
  expect((await added()).sort()).toEqual(['activated', 'cancelled'])
})

test('HELP stays on screen while an alert is open, on a phone and on the 1024x600 kiosk', async ({ device }) => {
  await helpButton(device).click()
  await expect(device.getByText('Is anyone hurt?')).toBeVisible()
  for (const size of [{ width: 390, height: 844 }, { width: 1024, height: 600 }]) {
    await device.setViewportSize(size)
    await expect(helpButton(device)).toBeInViewport({ ratio: 1 })
  }
  // the whole alert card fits the kiosk too
  await expect(device.getByRole('button', { name: 'This was a false alarm' })).toBeInViewport({ ratio: 1 })
  await expect(device.getByRole('button', { name: /^Quiet/ })).toBeInViewport({ ratio: 1 })
})

test('a desk reloaded while the server can not be reached stays signed in', async ({ responder }) => {
  const police = await responder('police')
  await police.route('**/api/auth/me', (route) => route.abort())
  await police.reload()
  await expect(police.getByText('Cannot reach the server. Trying again')).toBeVisible()
  await police.unroute('**/api/auth/me')
  await expect(police.getByText('No active incidents')).toBeVisible()
})

test('a responder marks a false alarm: the device says so and how to get help again', async ({ device, responder }) => {
  const police = await responder('police')
  await helpButton(device).click()
  await accept(police).click()
  await expect(device.getByText(/police responder accepted/i).first()).toBeVisible()
  // closed by someone else while the person is on another screen
  await device.getByRole('button', { name: 'Timeline' }).click()
  const open = (await incidents()).find((e) => e.outcome === 'acknowledged')
  await closeAsFalseAlarm(open.id, 'responder_police', 'police123')
  await expect(device.getByText('This alert was marked as a false alarm. If you still need help, press HELP.')).toBeVisible()
  await expect(helpButton(device)).toBeInViewport()
})

test('HELP on Timeline and Settings starts the same countdown; typing H does not', async ({ device }) => {
  const stop = device.getByRole('button', { name: /^STOP/ })
  for (const tab of ['Timeline', 'Settings']) {
    await device.getByRole('button', { name: tab, exact: true }).click()
    for (const size of [{ width: 390, height: 844 }, { width: 1024, height: 600 }]) {
      await device.setViewportSize(size)
      await expect(helpButton(device)).toBeInViewport({ ratio: 1 })
    }
    if (tab === 'Settings') {
      await device.getByLabel('Keyword').press('h')
      await expect(stop).toHaveCount(0)
    }
    await helpButton(device).click()
    await stop.click()
    await expect(device.getByText(/alert cancelled/i).first()).toBeVisible()
  }
})
