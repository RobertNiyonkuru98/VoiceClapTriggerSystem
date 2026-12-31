// Every alert line on the screen, in one place (mirrors mteas/messages.py; easy to translate).
// Honesty rule: only "accepted" may say that help is coming.

const TEXT = {
  sending: { icon: 'state-sending', tone: 'pending', line: 'Sending your alert.' },
  queued: {
    icon: 'state-saved-offline',
    tone: 'pending',
    line: 'No connection. Your alert is saved and we keep trying. If you can, shout for someone nearby.',
  },
  failed: { icon: 'state-failed', tone: 'bad', line: 'Your alert could not be sent. Shout for someone nearby.' },
  sent: { icon: 'state-received', tone: 'pending', line: 'Your alert was received. Waiting for a responder.' },
  escalated: { icon: 'state-no-answer', tone: 'pending', line: 'No answer yet. We are still trying.' },
  accepted: { icon: 'state-help-coming', tone: 'ok', line: null },
  resolved: { icon: 'state-closed', tone: 'calm', line: 'This alert is closed.' },
  cancelled: { icon: 'state-cancelled', tone: 'calm', line: 'Alert cancelled. No one was alerted.' },
  false_alarm: { icon: 'state-false-alarm', tone: 'calm', line: 'Marked as a false alarm.' },
}

export const ALERT_STATUSES = Object.keys(TEXT)

// Statuses from which the person can still say it was a false alarm.
export const canMarkFalse = (a) => !!a && a.event_id !== null && ['sent', 'accepted', 'escalated'].includes(a.status)

export function alertText(alert) {
  const t = TEXT[alert.status]
  if (!t) return null
  if (alert.status === 'cancelled' && alert.earlierOpen) {
    return { ...t, line: 'New alert cancelled. Your earlier alert is still open.' }
  }
  if (alert.status === 'false_alarm' && alert.byOthers) {
    return { ...t, line: 'This alert was marked as a false alarm. If you still need help, press HELP.' }
  }
  if (alert.source === 'door' && ['sending', 'sent'].includes(alert.status)) {
    return {
      ...t,
      line:
        alert.status === 'sending'
          ? 'Door opened while watched. Sending your alert.'
          : 'Door opened while watched. The alert was received. Waiting for a responder.',
    }
  }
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
      { value: 'yes', label: 'Yes', icon: 'state-accepted' },
      { value: 'no', label: 'No', icon: 'state-cancelled' },
    ],
  },
  situation: {
    line: 'What is happening? Fire, medical, or danger?',
    answers: [
      { value: 'fire', label: 'Fire', icon: 'service-fire' },
      { value: 'medical', label: 'Medical', icon: 'service-health' },
      { value: 'danger', label: 'Danger', icon: 'service-police' },
    ],
  },
}

export const QUIET_TEXT = {
  off: { label: 'Quiet', hint: 'Stop sound and listening', icon: 'mute' },
  on: { label: 'Quiet is on', hint: 'Screen only. Press to turn sound on', icon: 'mute' },
}

// live listening: off unless someone at home turns it on
export const LISTENING = {
  sign: 'A responder can hear you',
  stop: 'Stop listening to me',
  title: 'Let a responder listen',
  on: 'Listening allowed: on',
  off: 'Listening allowed: off',
  explain:
    'Off unless you turn it on here. When it is on, a responder who has accepted your alert can hear this room through the microphone, for up to 5 minutes. They cannot talk to you. This screen says "A responder can hear you" the whole time, and you can press "Stop listening to me". Nobody else can listen, and MTEAS does not record it. It works only while this screen is open.',
}

// The household option for someone who can not clap. The device screen and the phone app
// say the same before it can be turned on.
export const HELP_THRICE = {
  title: 'HELP three times, without claps',
  off: 'Turn on HELP three times',
  on: 'Turn off HELP three times',
  explain:
    'For someone whose hands are tied or hurt. Off unless you turn it on here. When it is on, saying HELP three times within 15 seconds starts the countdown with no claps. HELP followed by claps works as before.',
  risk: 'More false alarms are possible. No claps are checked, so a person nearby, a child playing, a television, a radio or a film saying "help" three times can start an alert. So can a similar word said over and over, such as "held" or "health". If nobody presses STOP before the countdown ends, it is sent. If no service is named, it goes to police, health and fire.',
  confirm: 'Yes, turn it on',
  cancel: 'No, keep it off',
}

// A failed voice attempt (the spoken copies are in mteas/messages.py).
export const ATTEMPT = {
  claps: (count, required) =>
    `${count === 0 ? 'I did not hear a clap.' : `I heard ${count} clap${count === 1 ? '' : 's'}.`} Clap ${required} times again.`,
  word: 'I did not understand the word. Clap again, then say Police, Health or Fire.',
  failed: 'No new alert was sent. To get help, press the HELP button.',
}

export const SILENT = {
  label: 'Silent help',
  hint: 'Press and hold. No sound.',
  practiceHint: 'Practice: press and hold. Nothing is sent.',
}

// Practice mode: nothing is sent, and every screen says so.
export const PRACTICE = {
  sign: 'Practice. Nothing is sent.',
  endsIn: (min) => `Ends by itself in ${min} ${min === 1 ? 'minute' : 'minutes'}.`,
  real: 'This is real: send HELP',
  end: 'End practice',
  start: 'Practice mode',
  ask: 'Start practice? While you practise, pressing HELP sends nothing.',
  yes: 'Yes, start practice',
  no: 'No, go back',
  helpHint: 'Practice press. Hold for real help.',
  stages: {
    ready: { icon: 'state-test', title: 'Practice', line: 'Say the word and clap, or press a button. Nothing is sent.' },
    sending: { icon: 'state-sending', title: 'Practice: sending', line: 'A real alert would be sent now. Nothing was sent.' },
    waiting: { icon: 'state-received', title: 'Practice: waiting', line: 'A real alert would now wait for a responder.' },
    coming: {
      icon: 'state-help-coming',
      title: 'Help is coming',
      line: 'This is only an example of what you see when a responder accepts. No one is coming.',
    },
    cancelled: { icon: 'state-cancelled', title: 'Practice: stopped', line: 'You stopped the countdown. Nothing was sent.' },
  },
}

// People around the home. They are not responders: nothing here may sound official.
export const helpersText = {
  told: (n, simulated) =>
    `${simulated ? 'Demo message (no real text was sent)' : 'Message'} to ${n} ${n === 1 ? 'person' : 'people'} near you.`,
  going: (name) => `${name} says they are coming.`,
  kind: { trusted: 'Someone you chose', volunteer: 'Community first responder' },
  unofficial: 'Not an official responder.',
}

// Connection and power, shown above every screen (the spoken copies are in mteas/messages.py).
export const RESTORED_MS = 20000

export function statusNotices(connection, power, now) {
  const out = []
  const recently = (at) => !!at && now - at < RESTORED_MS
  if (connection?.status === 'lost') {
    out.push({
      key: 'lost',
      tone: 'warn',
      icon: 'state-saved-offline',
      title: 'No connection',
      line: 'HELP still saves your alert. In danger, shout for someone nearby.',
    })
  } else if (recently(connection?.restoredAt)) {
    out.push({ key: 'back', tone: 'calm', icon: 'link-online', title: 'Connection is back', line: '' })
  }
  if (power?.state === 'battery') {
    out.push({ key: 'battery', tone: 'warn', icon: 'power-battery', title: 'Power is off', line: 'Running on battery.' })
  } else if (power?.state === 'battery_low') {
    out.push({
      key: 'battery_low',
      tone: 'warn',
      icon: 'power-battery-low',
      title: 'Battery low',
      line: 'Connect the power. This device may stop soon.',
    })
  } else if (recently(power?.restoredAt)) {
    out.push({ key: 'mains', tone: 'calm', icon: 'link-online', title: 'Power is back', line: '' })
  }
  return out
}

// The backup text for an alert that did not get through. Never says anyone got it.
export function backupLines(backup) {
  if (!backup) return null
  if (backup.status === 'no_contacts') return { title: 'No backup text', line: 'No one is set to get one.' }
  if (backup.status === 'failed') return { title: 'Backup text failed', line: 'It could not be sent.' }
  const names = backup.to.map((p) => p.name).join(', ')
  return backup.simulated
    ? { title: 'Demo: no real text sent', line: `A real device would text ${names}.` }
    : { title: 'Backup text sent', line: `To ${names}. We do not know if they got it.` }
}
