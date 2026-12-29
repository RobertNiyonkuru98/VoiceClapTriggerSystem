import { test } from 'node:test'
import assert from 'node:assert/strict'
import { cleanToken, linkProblem } from '../src/lib/link.js'
import { emergencyLinks } from '../src/lib/lines.js'

test('device codes', () => {
  assert.equal(cleanToken('  dev_0123456789abcdef01234567\n'), 'dev_0123456789abcdef01234567')
  assert.equal(cleanToken('https://example.com/x'), null)
  assert.equal(cleanToken(''), null)
  assert.match(linkProblem(401), /does not know/)
})

test('call and text links are prefilled for 112 and only built, never opened', () => {
  const { tel, sms } = emergencyLinks('Kagabo', 'fire')
  assert.equal(tel, 'tel:112')
  assert.ok(sms.startsWith('sms:112?body='))
  assert.equal(decodeURIComponent(sms.split('body=')[1]), 'EMERGENCY at the home of Kagabo. I need the fire service.')
})
