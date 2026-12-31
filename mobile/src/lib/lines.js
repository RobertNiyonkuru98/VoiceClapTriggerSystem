// What the phone says, and the two "outside MTEAS" links. Alert lines themselves come from
// device/src/lib/alertText.js, so the voice and the screen can not disagree.
export const EMERGENCY_NUMBER = '112'

export const countdownLine = (seconds, what) =>
  `Emergency alert in ${seconds} seconds. Category: ${what}. Press stop to cancel.`

export const WARN_BATTERY = 'Battery low. Plug in the phone.'
export const WARN_OFFLINE = 'No internet connection. Alerts can not be sent right now.'

// the hands-free lines, as in mteas/messages.py
export const keywordLine = (claps) => `Keyword heard. Begin the ${claps} clap sequence.`
export const clapsHeard = (count) => `You clapped ${count} times.`
export const SAY_WORD = 'Speak the modifier word now, or stay silent.'
export const retryClaps = (count, required) =>
  `${count === 0 ? 'I did not hear a clap.' : `I heard ${count} clap${count === 1 ? '' : 's'}.`} Clap ${required} times again.`
export const RETRY_WORD = 'I did not understand the word. Clap again, then say Police, Health or Fire.'
export const ATTEMPT_FAILED = 'That did not work. No new alert was sent. To get help, press the HELP button.'

const NEED = { police: 'the police', health: 'medical help', fire: 'the fire service' }

// Only ever opened from a tap on a button: the phone shows its dialler or message app,
// filled in, and the person decides whether to call or send.
export function emergencyLinks(household, service) {
  const where = household ? ` at the home of ${household}` : ''
  const text = `EMERGENCY${where}. I need ${NEED[service] || 'help'}.`
  return { tel: `tel:${EMERGENCY_NUMBER}`, sms: `sms:${EMERGENCY_NUMBER}?body=${encodeURIComponent(text)}` }
}

// with "HELP three times" turned on
export const keywordLineRepeat = (claps) => `Keyword heard. Clap ${claps} times, or keep saying help.`
export const retryClapsRepeat = (count, claps) => `${retryClaps(count, claps).slice(0, -1)}, or keep saying help.`
export const REPEAT_HEARD = 'I heard help three times. Say Police, Health or Fire, or stay silent.'
