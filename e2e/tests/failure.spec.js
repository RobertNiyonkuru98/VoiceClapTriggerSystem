import { test, expect, helpButton, accept, incidents, newIncident, closeAsFalseAlarm } from '../fixtures.js'
import { DEVICE_WS } from '../stack.js'

const added = async (before) => (await incidents()).filter((e) => !before.some((b) => b.id === e.id))
const sign = (page) => page.getByText('Practice. Nothing is sent.')
const realButton = (page) => page.getByRole('button', { name: 'This is real: send HELP' })
const silent = (page) => page.getByRole('button', { name: /^Silent help/ })

async function startPractice(page) {
  await page.getByRole('button', { name: 'Practice mode' }).click()
  await page.getByRole('button', { name: 'Yes, start practice' }).click()
  await expect(sign(page)).toBeVisible()
}

async function engine() {
  const node = new WebSocket(DEVICE_WS)
  await new Promise((ok, fail) => {
    node.onopen = ok
    node.onerror = fail
  })
  return (frame) => node.send(JSON.stringify(frame))
}

async function hold(page, locator, ms) {
  await locator.hover()
  await page.mouse.down()
  await page.waitForTimeout(ms)
  await page.mouse.up()
}

// practice is kept by the node, not by the page
test.afterEach(async () => {
  const send = await engine()
  send({ type: 'practice', on: false })
  send({ type: 'cancel' })
  send({ type: 'quiet', on: false }) // a silent alert stays silent until it is closed
})

test('practice: the whole flow is rehearsed and nothing reaches the responders', async ({ device, responder }) => {
  const police = await responder('police')
  const before = await incidents()
  await startPractice(device)

  await helpButton(device).click()
  await expect(device.getByText('Practice: sending in')).toBeVisible()
  await expect(sign(device)).toBeVisible()
  await expect(device.getByText(/only an example of what you see/i).first()).toBeVisible()
  await expect(realButton(device)).toBeInViewport()

  await device.getByRole('button', { name: 'End practice' }).click()
  await expect(sign(device)).toHaveCount(0)
  expect(await added(before)).toEqual([])
  await expect(police.getByText('No active incidents')).toBeVisible()
})

test('practice: "This is real" sends a real alert', async ({ device, responder }) => {
  const police = await responder('police')
  await startPractice(device)
  await realButton(device).click()
  await expect(sign(device)).toHaveCount(0)
  await expect(accept(police)).toBeVisible()
})

test('practice: holding HELP sends a real alert', async ({ device, responder }) => {
  const police = await responder('police')
  const before = await incidents()
  await startPractice(device)
  await hold(device, helpButton(device), 2300)
  await expect(sign(device)).toHaveCount(0)
  await expect(accept(police)).toBeVisible()
  expect((await added(before)).map((e) => e.outcome)).toEqual(['activated'])
})

test('silent help needs holding, keeps the cancel window, and reaches police', async ({ device, responder }) => {
  const police = await responder('police')
  const stop = device.getByRole('button', { name: /^STOP/ })
  const before = await incidents()

  await silent(device).click() // a knock is not enough
  await device.waitForTimeout(1800)
  await expect(stop).toHaveCount(0)

  await hold(device, silent(device), 1800)
  await expect(stop).toBeVisible()
  await expect(device.getByRole('button', { name: /^Quiet is on/ })).toBeVisible()
  const id = await newIncident(before)
  await expect(police.getByText(new RegExp(`#${id}\\b`)).first()).toBeVisible()
})

test('a missed clap gets one retry, then the HELP button is offered and nothing is sent', async ({ device }) => {
  const before = await incidents()
  const send = await engine()
  send({ type: 'inject_keyword', phrase: 'help' })
  send({ type: 'inject_claps', count: 1 })
  await expect(device.getByText('I heard 1 clap. Clap 2 times again.').first()).toBeVisible()
  send({ type: 'inject_claps', count: 0 })
  await expect(device.getByText('No new alert was sent. To get help, press the HELP button.').first()).toBeVisible()
  await expect(device.getByRole('button', { name: /^STOP/ })).toHaveCount(0)
  expect(await added(before)).toEqual([])
})

test('responders see how many false alarms the home had', async ({ device, responder }) => {
  const police = await responder('police')
  let before = await incidents()
  await helpButton(device).click()
  await closeAsFalseAlarm(await newIncident(before))
  before = await incidents()
  await helpButton(device).click()
  await newIncident(before)
  await expect(police.getByText(/false alarms from this home in the last 30 days: \d+\. respond as usual/i)).toBeVisible()
  await expect(accept(police)).toBeEnabled()
})
