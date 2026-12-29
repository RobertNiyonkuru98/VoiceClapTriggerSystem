// Keeps track of the phone's own voice, so the app never takes its own lines as commands.
// `speak(text, interrupt)` resolves when the line has been said; `stop()` silences it.
export function createSpeech({ speak, stop, timers = globalThis }) {
  let generation = 0
  const pending = new Set() // one entry per line still being said
  let waiters = []

  function finish(line) {
    if (!pending.delete(line)) return
    timers.clearTimeout(line.timer)
    if (!pending.size) {
      waiters.forEach((done) => done())
      waiters = []
    }
  }
  // the phone never reports an end for a line that was cut off
  const drop = () => [...pending].forEach(finish)

  return {
    say(text, interrupt = true) {
      generation += 1
      const line = {}
      const cut = interrupt ? [...pending] : []
      pending.add(line)
      cut.forEach(finish)
      // some phones never report the end at all: do not stay deaf
      line.timer = timers.setTimeout(() => finish(line), 3000 + text.length * 120)
      speak(text, interrupt).then(
        () => finish(line),
        () => finish(line),
      )
    },
    hush() {
      drop()
      stop()
    },
    generation: () => generation,
    speaking: () => pending.size > 0,
    wait: () => (pending.size ? new Promise((done) => waiters.push(done)) : Promise.resolve()),
  }
}
