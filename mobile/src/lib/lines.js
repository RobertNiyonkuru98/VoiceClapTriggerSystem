// What the phone says, and the two "outside MTEAS" links. Alert lines themselves come from
// device/src/lib/alertText.js, so the voice and the screen can not disagree.
export const EMERGENCY_NUMBER = '112'

export const countdownLine = (seconds, what) =>
  `Emergency alert in ${seconds} seconds. Category: ${what}. Press stop to cancel.`

export const WARN_BATTERY = 'Battery low. Plug in the phone.'
export const WARN_OFFLINE = 'No internet connection. Alerts can not be sent right now.'

const NEED = { police: 'the police', health: 'medical help', fire: 'the fire service' }

// Only ever opened from a tap on a button: the phone shows its dialler or message app,
// filled in, and the person decides whether to call or send.
export function emergencyLinks(household, service) {
  const where = household ? ` at the home of ${household}` : ''
  const text = `EMERGENCY${where}. I need ${NEED[service] || 'help'}.`
  return { tel: `tel:${EMERGENCY_NUMBER}`, sms: `sms:${EMERGENCY_NUMBER}?body=${encodeURIComponent(text)}` }
}
