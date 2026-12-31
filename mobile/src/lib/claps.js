// Clap counting and word matching, the same rules as mteas/clap_detector.py,
// mteas/modifier_processor.py and mteas/configuration.py. Pure: unit-tested.
export const KEYWORD = 'help'
export const CLAPS_NEEDED = 2
export const KEYWORD_MS = 4500
export const CLAP_MS = 5000
export const WORD_MS = 4500
export const CALIBRATE_MS = 1500
export const SETTLE_MS = 500 // the first sound after the microphone opens: its start-up is loud
export const QUIET_WINDOWS = 5 // how many quiet keyword windows the room level is taken from
export const RETRIES = 1
export const BLOCK_S = 372 / 16000 // one energy value from the phone (EarsPlugin)

const CATEGORIES = {
  fire: ['fire', 'burning', 'smoke', 'flame'],
  health: ['health', 'medical', 'ambulance', 'sick', 'hurt', 'injured', 'help', 'emergency'],
  danger: ['danger', 'police', 'attack', 'violence', 'safe', 'threat'],
}
const CLAP_CATEGORIES = { 2: 'health', 3: 'fire', 4: 'danger' }
const NOISE = new Set('a ah hm huh mm oh the uh um'.split(' '))
// Short word lists for a second reading of the same recording (Vosk grammars; [unk] = any other
// word). Alone they are far too eager - with only "help" to choose from, "hen" and "shelf" are
// read as "help" - so they only ever confirm what the open reading half heard.
export const ALTERNATIVES = 3 // open guesses that may back the service list's word
export const KEYWORD_GRAMMAR = [KEYWORD, '[unk]']
export const SERVICE_GRAMMAR = [...Object.values(CATEGORIES).flat(), '[unk]']
// The second reading is only run when the rules can use it: for HELP when the open reading has
// "hell", for a service when it names none.
export const HELP_SECOND = { onlyWith: ['hell'] }
export const SERVICE_SECOND = { unlessWith: Object.values(CATEGORIES).flat() }
export const words = (phrase) => (phrase || '').toLowerCase().split(/\s+/).filter(Boolean)
const GENERIC = ['help', 'emergency'] // routed to health, but they name no service

// "HELP three times" (a setting, off unless turned on): this many, this close together.
// 15 s spans the first HELP, the spoken reply and the clap window.
export const REPEAT_COUNT = 3
export const REPEAT_WINDOW_MS = 15000

// `open` is what was heard with every English word possible, `listed` with the short list only.
// A quiet or clipped "help" is often written "hell": that counts only if the list agrees.
// How many HELPs one recording holds, by that rule: each "hell" needs its own "help" in the list.
export function countHelps(open, listed = '') {
  const heard = words(open)
  const direct = heard.filter((w) => w.includes(KEYWORD)).length
  const hells = heard.filter((w) => w === 'hell').length
  const spare = words(listed).filter((w) => w === KEYWORD).length - direct
  return direct + Math.max(0, Math.min(hells, spare))
}

export const keywordHeard = (open, listed = '') => countHelps(open, listed) > 0

// The service word of a recording. The open reading wins. If words were said that it can not
// name, the list's one or two words are taken: never out of a sentence, and only if one of them
// is also among the open reading's own best guesses (without that, "tired" chose the fire service).
export function servicePhrase(open, listed = '', guesses = []) {
  if (classify(open) || !words(open).some((w) => !NOISE.has(w))) return open || ''
  const picked = words(listed)
  const backed = picked.some((w) => guesses.some((g) => words(g).includes(w)))
  return backed && picked.length <= 2 && classify(listed) && !picked.includes('[unk]') ? listed : open
}

const middle = (values) => [...values].sort((a, b) => a - b)[Math.floor(values.length / 2)]

// The loudness numbers without the microphone's start-up.
export const settled = (energies, blockS = BLOCK_S) => energies.slice(Math.ceil(SETTLE_MS / 1000 / blockS))

// The room level of one recording (0 if it is empty).
export const roomLevel = (energies) => (energies.length ? middle(energies) : 0)

// The level a sound must pass to count as a clap. Measured on a TECNO Spark 10C: a quiet room
// is about 50, speech up to about 500, claps at 30 cm 1000 to 2200 (after smoothing).
// The middle value of the room sample is used, so a tap or a cough while it is taken can not
// lift the level above the claps; and the level stays under them unless the room itself is loud.
export function suggestThreshold(ambient, factor = 8, min = 700, max = 900) {
  if (!ambient.length) return min
  const room = middle(ambient)
  return Math.floor(Math.min(Math.max(Math.min(Math.max(room * factor, min), max), room * 2), 3000))
}

export const smoothed = (energies) =>
  energies.map((_, i) => {
    const part = energies.slice(Math.max(0, i - 1), i + 2)
    return part.reduce((a, b) => a + b, 0) / part.length
  })

// The loudest value as countClaps compares it with the threshold.
export const peakLevel = (energies) => Math.round(smoothed(energies).reduce((a, b) => Math.max(a, b), 0))

// One clap = one run of loud blocks; runs closer than the refractory gap are one.
export function countClaps(energies, threshold, blockS = BLOCK_S, refractoryS = 0.25) {
  const smooth = smoothed(energies)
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
  const said = words(phrase).filter((w) => !NOISE.has(w))
  return !said.length || classify(said.join(' ')) !== null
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

// The service after three HELPs: only a word that names one. Silence, anything else and more
// "help" all mean no service was chosen, so every service is told.
export function decideRepeat(phrase) {
  const found = match(words(phrase).filter((w) => !GENERIC.includes(w)).join(' '))
  return { category: found?.category ?? null, word: found?.word ?? null, named: !!found }
}
