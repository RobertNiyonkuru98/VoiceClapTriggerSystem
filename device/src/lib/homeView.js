import { ATTEMPT, PRACTICE } from './alertText.js'

// What the state panel on Home shows when no alert card has taken its place. Pure.
const DEAF = ['unavailable', 'error', 'no_speech']

export function homePanel(engine, mic, attempt = null, practice = null) {
  const s = engine.state
  // what went wrong comes before the plain state
  if (attempt?.stage === 'retry' && s !== 'waiting_modifier') {
    return {
      tone: 'pending',
      icon: 'state-clap',
      title: 'Clap again',
      line: attempt.reason === 'word' ? ATTEMPT.word : ATTEMPT.claps(attempt.count, attempt.required),
    }
  }
  if (attempt?.stage === 'failed') {
    return { tone: 'failed', icon: 'state-failed', title: 'That did not work', line: ATTEMPT.failed }
  }
  if (practice && s !== 'collecting_claps' && s !== 'waiting_modifier') {
    return { tone: `practice panel--${practice.stage === 'coming' ? 'accepted' : 'plain'}`, ...PRACTICE.stages[practice.stage] }
  }
  const notListening = {
    tone: 'plain',
    icon: 'state-not-listening',
    title: 'Not listening',
    line: 'You can still press HELP.',
  }
  if (s === 'collecting_claps') {
    return {
      tone: 'ready',
      icon: 'state-clap',
      title: `Clap heard ${engine.claps} of ${engine.required}`,
      line: engine.message,
    }
  }
  if (s === 'waiting_modifier') {
    return { tone: 'plain', icon: 'state-choose-service', title: 'Say Police, Health or Fire', line: 'Or touch a sign.' }
  }
  if (s === 'sent') return { tone: 'plain', icon: 'state-sending', title: 'Alert raised', line: '' }
  if (s === 'cancelled') {
    return { tone: 'plain', icon: 'state-cancelled', title: 'Alert cancelled', line: 'No one was alerted.' }
  }
  // never show "Ready" while the microphone cannot hear
  if (s === 'listening' && !DEAF.includes(mic.status)) {
    return { tone: 'ready', icon: 'state-listening', title: 'Ready', line: 'Say the word, clap, or touch a sign' }
  }
  return notListening
}

// Step rows under the alert card: only what the status proves has happened.
export function alertSteps(alert) {
  const sent = { icon: 'state-sending', text: 'Sent' }
  const received = { icon: 'state-received', text: 'Received' }
  switch (alert.status) {
    case 'queued':
      return [{ icon: 'state-saved-offline', text: 'Saved on this device' }]
    case 'sent':
      return [sent, received]
    case 'escalated':
      return [sent, received, { icon: 'state-no-answer', text: 'No answer yet' }]
    case 'accepted':
      return [
        sent,
        received,
        {
          icon: 'state-accepted',
          unit: alert.unit,
          text: alert.unit === 'Control room' ? 'Control room accepted' : `${alert.unit || 'Responder'} accepted`,
        },
      ]
    default:
      return []
  }
}
