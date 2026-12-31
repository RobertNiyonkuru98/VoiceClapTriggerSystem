// When a recording may end before its full length. EarsPlugin reports each recording as it goes
// ({ energies: the new blocks, text: utterances the recogniser has closed, partial: words still
// open }) and ends it when the rule here says so. Time is counted in audio, not by a clock.
// Pure: unit-tested.
import { BLOCK_S, classify, countClaps, smoothed, words } from './claps.js'

export const CLAP_QUIET_MS = 1200 // after the claps wanted: room for one more
export const STABLE_MS = 800 // words still open, but no new one for this long
export const MORE_HELP_MS = 1200 // with "HELP three times": time for the next HELP
export const MORE_WORDS_MS = 1000 // words that name no service yet: it may still come

// Words: done when the recogniser closed the utterance (it does so after a short silence) or no
// new word came for a while, and then `hold(said)` ms after the last new word. Null = wait on.
export function untilSaid(hold, blockS = BLOCK_S) {
  let blocks = 0
  let last = ''
  let since = 0
  return ({ energies = [], text = '', partial = '' }) => {
    blocks += energies.length
    const said = `${text} ${partial}`.trim()
    if (said !== last) {
      last = said
      since = blocks
    }
    const more = said ? hold(said) : null
    if (more === null) return false
    const quiet = (blocks - since) * blockS * 1000
    // closed: nothing open any more
    return quiet >= Math.max(more, partial ? STABLE_MS : 0)
  }
}

// HELP: only a recording that may hold it ends early ("hell" goes to the second reading).
export const helpHold =
  (helpsNeeded = null) =>
  (said) => {
    const heard = words(said)
    const helps = heard.filter((w) => w.includes('help') || w === 'hell').length
    if (!helps) return null
    return helpsNeeded !== null && helps < helpsNeeded ? MORE_HELP_MS : 0
  }

const FILLERS = new Set('a ah hm huh mm oh the uh um'.split(' '))

// The service word. "help" names no service, so it waits a little for the word that does.
export function serviceHold(said) {
  const heard = words(said).filter((w) => !FILLERS.has(w))
  if (!heard.length) return null
  return classify(heard.filter((w) => w !== 'help' && w !== 'emergency').join(' ')) ? 0 : MORE_WORDS_MS
}

// Claps: the count wanted, then quiet. With `helpsNeeded` (that many more HELPs would do),
// someone saying HELP instead is not cut off.
export function untilClaps({ threshold, claps, helpsNeeded = null }, blockS = BLOCK_S) {
  const all = []
  const spoken = helpsNeeded === null ? null : untilSaid(() => 0, blockS)
  return ({ energies = [], text = '', partial = '' }) => {
    all.push(...energies)
    if (spoken) {
      const helps = words(`${text} ${partial}`).filter((w) => w.includes('help') || w === 'hell').length
      const ended = spoken({ energies, text, partial })
      if (helps) return ended && helps >= helpsNeeded
    }
    if (countClaps(all, threshold, blockS) < claps) return false
    const smooth = smoothed(all)
    let loud = smooth.length - 1
    while (loud >= 0 && smooth[loud] < threshold) loud -= 1
    return (smooth.length - 1 - loud) * blockS * 1000 >= CLAP_QUIET_MS
  }
}
