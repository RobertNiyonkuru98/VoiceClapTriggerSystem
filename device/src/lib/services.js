// The three one-touch services, in the order they are shown. The sign for each is
// design/icons/service-<name>.svg.
export const SERVICES = ['police', 'health', 'fire']
export const SERVICE_NAMES = { police: 'Police', health: 'Health', fire: 'Fire' }

// A responder unit ("Police", "Health", "Fire") -> service, else null.
export function unitService(unit) {
  const s = typeof unit === 'string' ? unit.toLowerCase() : ''
  return SERVICES.includes(s) ? s : null
}
