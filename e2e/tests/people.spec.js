import { test, expect, helpButton, newIncident, incidents, closeAsFalseAlarm } from '../fixtures.js'
import { APP } from '../stack.js'

// The link a person would get, read from the admin's simulated SMS outbox.
async function messageLink(admin, phone) {
  await admin.getByRole('link', { name: 'Community' }).click()
  await expect(admin.getByText('Simulated SMS outbox (demo only)')).toBeVisible()
  // newest first; the page refreshes every 10 s
  const rows = admin.getByRole('list', { name: 'Simulated messages' }).getByRole('listitem').filter({ hasText: phone })
  return rows.first().getByRole('link', { name: 'Open link' }).getAttribute('href')
}

async function adminPage(open) {
  const page = await open(`${APP}/login`)
  await page.locator('input[type=text]').fill('admin')
  await page.locator('input[type=password]').fill('admin123')
  await page.getByRole('button', { name: /sign in/i }).click()
  await expect(page.getByRole('link', { name: 'Community' })).toBeVisible()
  return page
}

test('a trusted person gets a link, says they are going, and sees a false alarm', async ({ open, device, responder }) => {
  await device.getByRole('button', { name: 'People' }).click()
  await device.getByLabel('Name', { exact: true }).fill('Grace')
  await device.getByLabel('Phone number').fill('+250 788 111 222')
  await device.getByLabel('Who they are to you').fill('neighbour')
  await device.getByRole('button', { name: 'Add person' }).click()
  await expect(device.getByText('1 of 5 chosen')).toBeVisible()
  await device.getByRole('button', { name: 'Home' }).click()

  const police = await responder('police')
  const before = await incidents()
  await helpButton(device).click()
  const id = await newIncident(before)
  await expect(device.getByText(/no real text was sent\) to 1 person/i)).toBeVisible()

  const link = await open(await messageLink(await adminPage(open), '+250788111222'))
  await expect(link.getByRole('heading', { name: 'Test Home (Rwanda) needs help' })).toBeVisible()
  await expect(link.getByText('The address is not shared with you.')).toBeVisible()
  await link.getByRole('button', { name: "I'm going" }).click()
  await expect(link.getByText('You said you are going.')).toBeVisible()

  await expect(device.getByText('Grace says they are coming.')).toBeVisible()
  await expect(device.getByText(/help is (on the way|coming)/i)).toHaveCount(0)
  await expect(police.getByText('Grace')).toBeVisible()

  await closeAsFalseAlarm(id)
  await expect(link.getByRole('heading', { name: 'Marked as a false alarm.' })).toBeVisible()
  await expect(link.getByRole('button', { name: "I'm going" })).toHaveCount(0)

  await device.getByRole('button', { name: 'People' }).click()
  await device.getByRole('button', { name: 'Remove Grace' }).click()
  await expect(device.getByText('0 of 5 chosen')).toBeVisible()
  await link.reload()
  await expect(link.getByText('This link is not valid or has expired.')).toBeVisible()
})

test('a community first responder hears of a health alert only once approved', async ({ open, device }) => {
  await device.getByRole('button', { name: 'People' }).click()
  await device.getByLabel('Your district and sector').fill('Gasabo, Remera')
  await device.getByRole('button', { name: 'Save sector' }).click()
  await device.getByRole('button', { name: 'Home' }).click()

  const volunteer = await open(`${APP}/signup/community`)
  await volunteer.getByLabel('Name', { exact: true }).fill('Jean')
  await volunteer.getByLabel('Phone number').fill('0788 333 444')
  await volunteer.getByLabel(/District and sector/).fill('gasabo remera')
  await volunteer.getByRole('checkbox').check()
  await volunteer.getByRole('button', { name: 'Ask to join' }).click()
  await expect(volunteer.getByText(/until an administrator approves you/i)).toBeVisible()

  const admin = await adminPage(open)
  await admin.getByRole('link', { name: 'Community' }).click()
  await admin.getByRole('button', { name: 'Approve' }).click()
  await expect(admin.getByRole('button', { name: 'Suspend' })).toBeVisible()

  const before = await incidents()
  await device.getByRole('group', { name: 'Call a service' }).getByRole('button', { name: 'Health' }).click()
  const id = await newIncident(before)
  await expect(device.getByText(/to 1 person near you/i)).toBeVisible()
  const link = await open(await messageLink(admin, '0788333444'))
  await expect(link.getByText(/you are a community first responder/i)).toBeVisible()

  await admin.getByRole('button', { name: 'Suspend' }).click()
  await link.reload()
  await expect(link.getByText('This link is not valid or has expired.')).toBeVisible()
  await closeAsFalseAlarm(id)
})
