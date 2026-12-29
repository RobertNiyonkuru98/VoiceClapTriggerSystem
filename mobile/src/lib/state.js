// device/'s reducer, plus what only a phone knows.
import { initialState, reduce } from '../../../device/src/lib/reducer.js'

export const phoneInitial = {
  ...initialState,
  conn: 'open',
  phone: {
    online: true,
    server: 'unknown', // unknown | ok | down
    rejected: false,
    lastHeard: null,
    battery: null,
    batteryLow: false,
    noUpdates: false,
    savedAt: null,
  },
}

export function phoneReduce(state, action) {
  if (action.type === 'phone') return { ...state, phone: { ...state.phone, ...action.patch } }
  if (action.type === 'ui/reset') return phoneInitial
  return reduce(state, action)
}

// Offer the dialler / message app when MTEAS alone may not reach anyone.
export function needsFallback(state) {
  if (state.engine.state === 'countdown') return false
  const status = state.alert?.status
  if (['queued', 'failed', 'escalated'].includes(status)) return true
  return !state.phone.online || state.phone.server === 'down' || (status === 'sent' && state.phone.noUpdates)
}
