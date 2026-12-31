// Timing: how long each recording lasts with early ending. Time is audio time, fed in the 4-block
// reports EarsPlugin sends.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { BLOCK_S, CLAP_MS, KEYWORD_MS, countClaps } from '../src/lib/claps.js'
import { helpHold, serviceHold, untilClaps, untilSaid } from '../src/lib/ending.js'

const ms = (seconds) => Math.round(seconds * 1000)

// `at(t)` gives { loud, text, partial } at second t. Returns when the rule ended it, else the cap.
function length(until, at, cap) {
  for (let i = 4; i * BLOCK_S * 1000 <= cap; i += 4) {
    const t = i * BLOCK_S
    const { text = '', partial = '' } = at(t)
    const energies = [3, 2, 1, 0].map((back) => (at((i - back) * BLOCK_S).loud ? 2000 : 55))
    if (until({ energies, text, partial })) return ms(t)
  }
  return cap
}
// a word said from `from` to `to`; the recogniser closes it `trail` s later
const said = (word, from, to, trail = 0.5) => (t) =>
  t < from + 0.2 ? {} : t < to + trail ? { partial: word } : { text: word }
const clapsAt = (...times) => (t) => ({ loud: times.some((c) => t >= c && t < c + 0.08) })

test('HELP ends about half a second after it, not at 4.5 s', () => {
  const took = length(untilSaid(helpHold()), said('help', 1, 1.5), KEYWORD_MS)
  assert.ok(took >= 2000 && took <= 2200, String(took))
})

test('without a closed utterance, a stable word still ends it', () => {
  const took = length(untilSaid(helpHold()), (t) => (t < 1.2 ? {} : { partial: 'help' }), KEYWORD_MS)
  assert.ok(took >= 2000 && took <= 2200, String(took))
})

test('a word still growing is not cut', () => {
  const grow = (t) => (t < 1 ? {} : t < 1.6 ? { partial: 'help' } : { partial: 'help help' })
  assert.ok(length(untilSaid(helpHold()), grow, KEYWORD_MS) >= 2400)
})

test('other talk and silence run the whole window', () => {
  assert.equal(length(untilSaid(helpHold()), said('hello there', 1, 1.8), KEYWORD_MS), KEYWORD_MS)
  assert.equal(length(untilSaid(helpHold()), () => ({}), KEYWORD_MS), KEYWORD_MS)
  assert.equal(length(untilSaid(serviceHold), said('the', 1, 1.2), KEYWORD_MS), KEYWORD_MS)
})

test('with HELP three times on, the next HELP has time, and the third ends it at once', () => {
  const one = length(untilSaid(helpHold(3)), said('help', 0.5, 1), KEYWORD_MS)
  assert.ok(one >= 1900 && one <= 2100, String(one))
  const slow = (t) => (t < 0.7 ? {} : t < 1.6 ? { text: 'help' } : { text: 'help help help' })
  assert.ok(length(untilSaid(helpHold(3)), slow, KEYWORD_MS) <= 1800)
})

test('a service word ends the window; "help" alone waits for one', () => {
  const fire = length(untilSaid(serviceHold), said('fire', 1, 1.5), KEYWORD_MS)
  assert.ok(fire <= 2200, String(fire))
  const late = (t) => (t < 1 ? {} : t < 2 ? { text: 'help' } : said('police', 1.8, 2.4)(t))
  const took = length(untilSaid(serviceHold), late, KEYWORD_MS)
  assert.ok(took >= 2800 && took <= 3100, String(took))
})

const rule = (helpsNeeded = null) => untilClaps({ threshold: 700, claps: 2, helpsNeeded })

test('claps: 1.2 s of quiet after the second, not 5 s', () => {
  const took = length(rule(), clapsAt(1, 1.6), CLAP_MS)
  assert.ok(took >= 2850 && took <= 3050, String(took))
})

test('a third clap within the quiet is still counted', () => {
  const energies = []
  const until = rule()
  const took = length((p) => (energies.push(...p.energies), until(p)), clapsAt(1, 1.6, 2.6), CLAP_MS)
  assert.equal(countClaps(energies, 700), 3)
  assert.ok(took >= 3850, String(took))
})

test('one clap, or none, runs the whole window', () => {
  assert.equal(length(rule(), clapsAt(1), CLAP_MS), CLAP_MS)
  assert.equal(length(rule(), () => ({}), CLAP_MS), CLAP_MS)
})

test('loud HELPs instead of claps are not cut off before the third', () => {
  const loud = (t) => ({ ...clapsAt(0.5, 1.1)(t), ...(t < 0.7 ? {} : { text: 'help' }) })
  assert.equal(length(rule(2), loud, CLAP_MS), CLAP_MS)
  const two = (t) => (t < 0.7 ? {} : { text: t < 1.5 ? 'help' : 'help help' })
  assert.ok(length(rule(2), two, CLAP_MS) <= 2500)
})
