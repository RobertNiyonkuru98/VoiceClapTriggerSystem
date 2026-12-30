// The internet goes, the power goes: the home is told, the alert is kept, a backup
// text is (only) simulated, and the responder gets one alert when it returns.
import { test, expect, helpButton, incidents, newIncident, closeAsFalseAlarm } from '../fixtures.js'

test('connection and power warnings, backup text, one alert after the return', async ({ device, responder }) => {
  const police = await responder('police')
  await device.getByRole('button', { name: 'Settings' }).click()
  await device.getByRole('button', { name: 'Show developer panel' }).click()

  // the backup numbers are copied while the server is there
  await device.getByRole('button', { name: 'People' }).click()
  await device.getByLabel('Name').fill('Marie')
  await device.getByLabel('Phone number').fill('+250 700 000 001')
  await device.getByLabel('Who they are to you').fill('neighbour')
  await device.getByRole('button', { name: 'Add person' }).click()
  await expect(device.getByRole('button', { name: 'Remove Marie' })).toBeVisible()

  await device.getByRole('button', { name: 'Developer' }).click()
  await device.getByRole('button', { name: 'Power cut' }).click()
  await expect(device.getByText('Power is off')).toBeVisible()
  await device.getByRole('button', { name: 'Cut the internet' }).click()
  await expect(device.getByText('No connection', { exact: true })).toBeVisible()

  const before = await incidents()
  await device.getByRole('button', { name: 'Home' }).click()
  await device.setViewportSize({ width: 800, height: 480 })     // a small wall screen
  await helpButton(device).click()
  await expect(device.getByRole('button', { name: /^STOP/ })).toBeInViewport()
  await device.setViewportSize({ width: 1280, height: 720 })
  await expect(device.getByText('Demo: no real text sent')).toBeVisible({ timeout: 30_000 })
  await expect(device.getByText('A real device would text Marie.')).toBeVisible()
  await device.screenshot({ path: '.run/offline.png', fullPage: true })

  await device.getByRole('button', { name: 'Developer' }).click()
  await device.getByRole('button', { name: 'Restore the internet' }).click()
  await expect(device.getByText('Connection is back')).toBeVisible()

  const id = await newIncident(before)
  await expect(police.getByText(`#${id}`).first()).toBeVisible()
  await expect(police.getByText('Home device on battery')).toBeVisible()
  await police.screenshot({ path: '.run/police.png', fullPage: true })
  expect((await incidents()).length).toBe(before.length + 1)

  // the question after a delivered alert brings the screen back Home
  await expect(device.getByText('Is anyone hurt?')).toBeVisible()
  await device.getByRole('button', { name: 'Developer' }).click()
  await device.getByRole('button', { name: 'Mains power' }).click()
  await expect(device.getByText('Power is back')).toBeVisible()
  await closeAsFalseAlarm(id)
  // leave the household as it was found
  await device.getByRole('button', { name: 'People' }).click()
  await device.getByRole('button', { name: 'Remove Marie' }).click()
  await expect(device.getByRole('button', { name: 'Remove Marie' })).toHaveCount(0)
})
