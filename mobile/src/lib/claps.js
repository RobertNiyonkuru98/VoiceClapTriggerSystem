// Clap counting and word matching, the same rules as mteas/clap_detector.py,
// mteas/modifier_processor.py and mteas/configuration.py. Pure: unit-tested.
export const KEYWORD = 'help'
export const CLAPS_NEEDED = 2
export const KEYWORD_MS = 4500
export const CLAP_MS = 5000
export const WORD_MS = 4500
export const CALIBRATE_MS = 1000
export const RETRIES = 1
export const BLOCK_S = 372 / 16000 // one energy value from the phone (EarsPlugin)

const CATEGORIES = {
  fire: ['fire', 'burning', 'smoke', 'flame'],
  health: ['health', 'medical', 'ambulance', 'sick', 'hurt', 'injured', 'help', 'emergency'],
  danger: ['danger', 'police', 'attack', 'violence', 'safe', 'threat'],
}
const CLAP_CATEGORIES = { 2: 'health', 3: 'fire', 4: 'danger' }
const NOISE = new Set('a ah hm huh mm oh the uh um'.split(' '))
const GENERIC = ['help', 'emergency'] // routed to health, but they name no service

export const keywordHeard = (phrase) => !!phrase && phrase.includes(KEYWORD)

// The level a sound must pass to count as a clap. Measured on a TECNO Spark 10C: a quiet room
// is about 50, speech up to about 500, claps at 30 cm 1000 to 2200 (after smoothing).
// The middle value of the room sample is used, so a tap or a cough while it is taken can not
// lift the level above the claps; and the level stays under them unless the room itself is loud.
export function suggestThreshold(ambient, factor = 8, min = 700, max = 900) {
  if (!ambient.length) return min
  const ordered = [...ambient].sort((a, b) => a - b)
  const room = ordered[Math.floor(ordered.length / 2)]
  return Math.floor(Math.min(Math.max(Math.min(Math.max(room * factor, min), max), room * 2), 3000))
}

// One clap = one run of loud blocks; runs closer than the refractory gap are one.
export function countClaps(energies, threshold, blockS = BLOCK_S, refractoryS = 0.25) {
  const smooth = energies.map((_, i) => {
    const part = energies.slice(Math.max(0, i - 1), i + 2)
    return part.reduce((a, b) => a + b, 0) / part.length
  })
  const runs = []
  let start = null
  smooth.forEach((e, i) => {
    if (e >= threshold && start === null) start = i
    else if (e < threshold && start !== null) {
      runs.push([start, i - 1])
      start = null
    }
  })
  if (start !== null) runs.push([start, smooth.length - 1])
  let count = 0
  let end = null
  for (const [from, to] of runs) {
    if (end === null || (from - end) * blockS >= refractoryS) count += 1
    end = to
  }
  return count
}

function match(phrase) {
  const text = (phrase || '').toLowerCase()
  if (!text) return null
  for (const [category, words] of Object.entries(CATEGORIES)) {
    const word = words.find((w) => text.includes(w))
    if (word) return { category, word }
  }
  return null
}
export const classify = (phrase) => match(phrase)?.category ?? null

// False only if real words were heard and none of them names anything.
export function understood(phrase) {
  const words = (phrase || '').toLowerCase().split(/\s+/).filter((w) => w && !NOISE.has(w))
  return !words.length || classify(words.join(' ')) !== null
}

// What an accepted attempt means. `word` is only the matched category word: the rest of
// what was heard is not sent anywhere. `named` = the person's own words chose it.
export function decide(phrase, claps) {
  const found = match(phrase)
  const own = (phrase || '').toLowerCase().split(/\s+/).filter((w) => !GENERIC.includes(w)).join(' ')
  return {
    category: found?.category ?? CLAP_CATEGORIES[claps] ?? null,
    word: found?.word ?? null,
    named: !!found && classify(own) === found.category,
  }
}
