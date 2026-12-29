// Watch my home, from the home screen to the police desk, with the demo door.
import { test, expect, accept, incidents, newIncident, closeAsFalseAlarm } from '../fixtures.js'
import { DEVICE_WS } from '../stack.js'

const added = async (before) => (await incidents()).filter((e) => !before.some((b) => b.id === e.id))
const tab = (page) => page.getByRole('button', { name: 'Watch', exact: true })
const openDoor = (page) => page.getByRole('button', { name: 'Open the door' }).click()

async function pressPin(page, pin) {
  for (const d of pin) await page.getByRole('button', { name: d, exact: true }).click()
}

// the watch is kept by the node, not by the page
async function reset() {
  const node = new WebSocket(DEVICE_WS)
  await new Promise((ok, fail) => {
    node.onopen = ok
    node.onerror = fail
  })
  for (const frame of [{ type: 'watch_disarm', pin: '2468' }, { type: 'watch_pin', pin: '', old: '2468' }, { type: 'sim_door', door: 'closed' }]) {
    node.send(JSON.stringify(frame))
  }
  node.close()
}
test.afterEach(reset)

test('the door opens while sleeping: warning, then police are told it was the door', async ({ device, responder }) => {
  const police = await responder('police')
  const before = await incidents()
  await tab(device).click()
  await device.getByRole('button', { name: /^Sleeping/ }).click()
  await expect(device.getByRole('heading', { name: 'Watching: Sleeping' })).toBeVisible()

  await openDoor(device)
  await expect(device.getByRole('heading', { name: 'Door opened' })).toBeVisible()
  await expect(device.getByRole('button', { name: /^Turn off watch/ })).toBeInViewport()

  const id = await newIncident(before)
  await expect(police.getByText(new RegExp(`#${id}\\b`)).first()).toBeVisible()
  await expect(police.getByText('Door opened while watched.')).toBeVisible()
  await expect(police.getByText(/less certain than a HELP press/)).toBeVisible()
  await expect(accept(police)).toBeEnabled()

  // the usual false-alarm handling, after which the door is watched again
  await closeAsFalseAlarm(id)
  await expect(device.getByText(/marked as a false alarm/i).first()).toBeVisible()
  await expect(device.getByText('Door not watched yet')).toBeVisible() // the door is still open
  await tab(device).click()
  await device.getByRole('button', { name: 'Close the door' }).click()
  await expect(device.getByRole('heading', { name: 'Watching: Sleeping' })).toBeVisible()
})

test('with a PIN, a wrong one does not stop it and the right one does', async ({ device }) => {
  const before = await incidents()
  await tab(device).click()
  await device.getByRole('button', { name: 'Choose a PIN' }).click()
  await pressPin(device, '2468')
  await expect(device.getByText('New PIN again')).toBeVisible()
  await pressPin(device, '2468')
  await expect(device.getByRole('button', { name: 'Change PIN' })).toBeVisible()
  await device.getByRole('button', { name: /^Sleeping/ }).click()
  await openDoor(device)

  await expect(device.getByRole('heading', { name: 'Door opened' })).toBeVisible()
  await device.keyboard.press('Escape')
  await pressPin(device, '1111')
  await expect(device.getByText('Wrong PIN.')).toBeVisible()
  await pressPin(device, '2468')
  await expect(device.getByRole('heading', { name: 'Watch is off' })).toBeVisible()
  await device.waitForTimeout(11_000) // past the end of the warning
  expect(await added(before)).toEqual([])
})
