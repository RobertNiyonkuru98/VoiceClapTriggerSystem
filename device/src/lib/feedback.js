// Pure helpers for the live-feedback strip on Home (no React, unit-tested).

export const LEVEL_STALE_MS = 1500
export const HEARD_FADE_MS = 6000

// "Hearing sound" when the level is clearly above ambient. The bridge's threshold is the clap
// threshold (louder than speech), so half of it is used; without one, a small fixed floor.
export function isHearing(level, threshold) {
  const floor = typeof threshold === 'number' && threshold > 0 ? Math.max(0.02, threshold * 0.5) : 0.04
  return level >= floor
}

export function levelStale(levelMeta, now) {
  return !levelMeta || !levelMeta.at || now - levelMeta.at > LEVEL_STALE_MS
}

export function levelWord({ mic, level, levelMeta, window, now }) {
  if (mic.status === 'simulated') return 'No microphone (simulated)'
  if (mic.status === 'no_speech') return 'Voice triggers off'
  if (mic.status === 'unavailable' || mic.status === 'error') return 'No microphone signal'
  if (levelStale(levelMeta, now)) {
    return window && window.name === 'keyword' && window.seconds_left === 0 ? 'Recognising speech...' : 'Waiting for audio'
  }
  return isHearing(level, levelMeta.threshold) ? 'Hearing sound' : 'Quiet'
}

export function windowLabel(w) {
  if (!w || w.name === 'idle') return null
  const left = typeof w.seconds_left === 'number' ? w.seconds_left : null
  if (w.name === 'keyword') {
    if (left === 0) return 'Recognising speech...'
    return left === null ? 'Listening for the keyword' : `Listening for the keyword - ${Math.ceil(left)} s`
  }
  if (w.name === 'claps') return left === null ? 'Clap now' : `Clap now - ${Math.ceil(left)} s left`
  if (w.name === 'modifier') {
    if (left === 0) return 'Recognising speech...'
    return left === null ? 'Say Health, Fire or Police' : `Say Health, Fire or Police - ${Math.ceil(left)} s left`
  }
  return null
}

export function heardVisible(heard, now) {
  return !!heard && now - heard.at < HEARD_FADE_MS
}

export function heardLabel(heard) {
  if (!heard) return null
  if (heard.stage === 'modifier') return heard.matched ? 'category recognised' : 'not a category'
  return heard.matched ? 'matched' : 'not matched'
}

export function micInfo(mic) {
  switch (mic.status) {
    case 'live':
      return { label: mic.name ? `Mic live - ${mic.name}` : 'Mic live', tone: 'ok', help: null }
    case 'no_speech':
      return {
        label: 'Voice triggers off',
        tone: 'bad',
        help: `${mic.detail || 'Speech recognition is not available'}. No audio is sent anywhere. The HELP button still works.`,
      }
    case 'simulated':
      return {
        label: 'Simulated (no mic)',
        tone: 'warn',
        help: 'The device is running with --simulate, so it cannot hear you. Restart without --simulate to use the microphone.',
      }
    case 'unavailable':
      return {
        label: 'Mic unavailable',
        tone: 'bad',
        help: 'No microphone could be opened. Check Windows Settings > Privacy > Microphone and run scripts/mic_check.py.',
      }
    case 'error':
      return {
        label: 'Mic error',
        tone: 'bad',
        help: 'The microphone stopped working; the device is retrying every 5 seconds.',
      }
    default:
      return { label: 'Mic status unknown', tone: 'warn', help: null }
  }
}

// ● ○ dots: `required` dots, `claps` filled.
export function clapDots(claps, required) {
  const n = Math.max(0, Math.min(10, Math.floor(required) || 0))
  const c = Math.max(0, Math.min(n, Math.floor(claps) || 0))
  return Array.from({ length: n }, (_, i) => i < c)
}
