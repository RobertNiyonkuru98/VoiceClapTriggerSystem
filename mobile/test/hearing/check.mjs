/* global console, process */
// The app's own rules (src/lib/claps.js) on what the recogniser made of synthetic speech (speak.py).
// Prints the counts, next to what the open reading alone would have done, and fails below the floor.
import { readFileSync } from 'node:fs'
import { REPEAT_COUNT, classify, countHelps, keywordHeard, servicePhrase, understood } from '../../src/lib/claps.js'

const heard = JSON.parse(readFileSync(process.argv[2], 'utf8'))
const failures = []
const floor = (ok, what) => ok || failures.push(what)
const pick = (window, kind, condition) =>
  heard.filter((h) => h.window === window && h.kind === kind && (!condition || h.condition === condition))
const count = (list, f) => list.filter(f).length

console.log('HELP window: taken as HELP (now | open reading alone, "help" only)')
const now = (h) => keywordHeard(h.text, h.listed)
const open = (h) => keywordHeard(h.text)
const rows = [...['clear', 'quiet', 'noisy', 'clipped'].map((c) => ['asked', c]), ['similar'], ['sentence'], ['noise']]
for (const [kind, condition] of rows) {
  const list = pick('keyword', kind, condition)
  console.log(`  ${condition ? `help, ${condition}` : kind}: ${count(list, now)} | ${count(list, open)} of ${list.length}`)
}
const asked = pick('keyword', 'asked')
floor(count(asked, now) >= 0.65 * asked.length, 'too few HELPs heard')
floor(count(pick('keyword', 'similar'), now) <= 0.2 * pick('keyword', 'similar').length, 'similar words trigger')
floor(count(pick('keyword', 'sentence'), now) === 0, 'an unrelated sentence triggers HELP')
floor(count(pick('keyword', 'noise'), now) === 0, 'noise triggers HELP')

// "HELP three times": one recording with three by itself. Across recordings the counts add up, so
// the HELPs per recording of other speech matter too.
console.log(`HELP three times: recordings with ${REPEAT_COUNT} HELPs (now | open reading alone, as the home device)`)
const three = (h) => countHelps(h.text, h.listed) >= REPEAT_COUNT
const alone = (h) => countHelps(h.text) >= REPEAT_COUNT
const helps = (list) => list.reduce((n, h) => n + countHelps(h.text, h.listed), 0)
for (const c of ['clear', 'quiet', 'noisy', 'clipped']) {
  const list = pick('keyword', 'thrice', c)
  console.log(`  said three times, ${c}: ${count(list, three)} | ${count(list, alone)} of ${list.length} (HELPs counted: ${helps(list)} of ${3 * list.length})`)
}
for (const kind of ['repeated', 'similar', 'sentence', 'talk', 'noise']) {
  const list = pick('keyword', kind)
  console.log(`  ${kind}: ${count(list, three)} | ${count(list, alone)} of ${list.length} (HELPs counted: ${helps(list)})`)
}
floor(count(pick('keyword', 'thrice', 'clear'), three) >= 0.5 * pick('keyword', 'thrice', 'clear').length, 'three HELPs missed')
floor(count(pick('keyword', 'sentence'), three) === 0, 'an unrelated sentence counts as three HELPs')
floor(count(pick('keyword', 'noise'), three) === 0, 'noise counts as three HELPs')
// The model writes a repeated "held" or "health" as "help help help": the single keyword's rule,
// kept on purpose. Measured 13 of 45; the floor only catches it getting worse.
for (const said of new Set(pick('keyword', 'repeated').map((h) => h.said))) {
  const list = pick('keyword', 'repeated').filter((h) => h.said === said)
  console.log(`    "${said}": ${count(list, three)} of ${list.length}`)
}
floor(count(pick('keyword', 'repeated'), three) <= 0.35 * pick('keyword', 'repeated').length, 'similar words count as three HELPs')

console.log('Service window: the service taken (now | open reading alone)')
const service = (h, listed) => classify(servicePhrase(h.text, listed ? h.listed : '', h.guesses))
for (const condition of ['clear', 'quiet', 'noisy']) {
  const list = pick('service', 'asked', condition)
  const right = (l) => count(list, (h) => service(h, l) === h.want)
  const wrong = (l) => count(list, (h) => service(h, l) && service(h, l) !== h.want)
  console.log(`  asked, ${condition}: right ${right(true)} | ${right(false)}, wrong ${wrong(true)} | ${wrong(false)} of ${list.length}`)
  floor(right(true) >= 0.5 * list.length && right(true) > right(false), `service words missed (${condition})`)
  floor(wrong(true) === 0, `wrong service (${condition})`)
}
for (const kind of ['word', 'held', 'sentence', 'noise']) {
  const list = pick('service', kind)
  console.log(
    `  unrelated ${kind}: named a service ${count(list, (h) => service(h, true))} | ${count(list, (h) => service(h, false))}` +
      `, silence ${count(list, (h) => understood(servicePhrase(h.text, h.listed, h.guesses)) && !service(h, true))} of ${list.length}`,
  )
}
const single = [...pick('service', 'word'), ...pick('service', 'held')]
floor(count(single, (h) => service(h, true)) <= 0.08 * single.length, 'unrelated words name a service')
floor(count(pick('service', 'sentence'), (h) => service(h, true)) <= 2, 'unrelated sentences name a service')
floor(count(pick('service', 'noise'), (h) => service(h, true)) === 0, 'noise names a service')

if (failures.length) {
  console.error(`FAILED: ${failures.join('; ')}`)
  process.exit(1)
}
