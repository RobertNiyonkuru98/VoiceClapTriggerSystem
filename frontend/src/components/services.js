// Police, health and fire: one sign and one word each. "danger" is the police service.
export const SERVICE_NAMES = { police: 'Police', health: 'Health', fire: 'Fire' }

export function serviceOf(category) {
  if (category === 'danger') return 'police'
  return Object.hasOwn(SERVICE_NAMES, category) ? category : null
}
