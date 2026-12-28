import { test, expect, helpButton, accept, ringing, incidents, newIncident } from '../fixtures.js'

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
