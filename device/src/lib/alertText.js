// Every alert line on the screen, in one place (mirrors mteas/messages.py; easy to translate).
// Honesty rule: only "accepted" may say that help is coming.

const TEXT = {
  sending: { icon: 'send', tone: 'pending', line: 'Sending your alert.' },
  queued: {
    icon: 'nolink',
    tone: 'pending',
    line: 'No connection. Your alert is saved and we keep trying. If you can, shout for someone nearby.',
  },
  failed: { icon: 'warn', tone: 'bad', line: 'Your alert could not be sent. Shout for someone nearby.' },
  sent: { icon: 'inbox', tone: 'pending', line: 'Your alert was received. Waiting for a responder.' },
  escalated: { icon: 'clock', tone: 'pending', line: 'No answer yet. We are still trying.' },
  accepted: { icon: 'check', tone: 'ok', line: null },
  resolved: { icon: 'closed', tone: 'calm', line: 'This alert is closed.' },
  cancelled: { icon: 'cross', tone: 'calm', line: 'Alert cancelled. No one was alerted.' },
  false_alarm: { icon: 'cross', tone: 'calm', line: 'Marked as a false alarm.' },
}

export const ALERT_STATUSES = Object.keys(TEXT)

// Statuses from which the person can still say it was a false alarm.
export const canMarkFalse = (a) => !!a && a.event_id !== null && ['sent', 'accepted', 'escalated'].includes(a.status)

export function alertText(alert) {
  const t = TEXT[alert.status]
  if (!t) return null
  if (alert.status !== 'accepted') return t
  // an admin accepted: not a "responder"
  if (alert.unit === 'Control room') return { ...t, line: 'The control room accepted. Help is on the way.' }
  const who = alert.unit ? `A ${alert.unit} responder` : 'A responder'
  return { ...t, line: `${who} accepted. Help is on the way.` }
}

// The short questions after an alert (the spoken copies are in mteas/messages.py).
export const QUESTIONS = {
  hurt: {
    line: 'Is anyone hurt?',
    answers: [
      { value: 'yes', label: 'Yes', icon: 'check' },
      { value: 'no', label: 'No', icon: 'cross' },
    ],
  },
  situation: {
    line: 'What is happening? Fire, medical, or danger?',
    answers: [
      { value: 'fire', label: 'Fire', icon: 'flame' },
      { value: 'medical', label: 'Medical', icon: 'medical' },
      { value: 'danger', label: 'Danger', icon: 'warn' },
    ],
  },
}

export const QUIET_TEXT = {
  off: { label: 'Quiet', hint: 'Stop sound and listening', icon: 'mute' },
  on: { label: 'Quiet is on', hint: 'Screen only. Press to turn sound on', icon: 'mute' },
}
