import Icon from '../../../device/src/components/Icon.jsx'
import { emergencyLinks, EMERGENCY_NUMBER } from '../lib/lines.js'
import { needsFallback } from '../lib/state.js'

const clock = (t) => new Date(t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })

function Badge({ icon, children }) {
  return (
    <p className="badge" role="status">
      <Icon name={icon} />
      <span>{children}</span>
    </p>
  )
}

export function Warnings({ state }) {
  const { phone, spool, alert } = state
  return (
    <>
      {!phone.online && <Badge icon="state-saved-offline">No internet. Alerts can not leave this phone right now.</Badge>}
      {phone.rejected && <Badge icon="state-failed">The server does not accept this phone&apos;s code. Link it again.</Badge>}
      {phone.online && !phone.rejected && phone.server === 'down' && (
        <Badge icon="state-unreachable">
          Cannot reach the MTEAS server. It may show this phone as silent
          {phone.lastHeard ? ` (last contact ${clock(phone.lastHeard)})` : ''}.
        </Badge>
      )}
      {phone.batteryLow && <Badge icon="state-failed">Battery low ({Math.round(phone.battery * 100)}%). Plug in the phone.</Badge>}
      {spool > 0 && (
        <Badge icon="state-saved-offline">
          {spool} unsent {spool === 1 ? 'alert' : 'alerts'} saved. Keep this app open: it only retries while open.
          {alert?.status === 'queued' && phone.savedAt ? ` Raised ${clock(phone.savedAt)}.` : ''}
        </Badge>
      )}
      {phone.noUpdates && alert?.status === 'sent' && (
        <Badge icon="state-no-answer">This server can not tell this phone when someone accepts.</Badge>
      )}
    </>
  )
}

// Never automatic: nothing opens until one of these is tapped.
export function Fallback({ state, open }) {
  if (!needsFallback(state)) return null
  const links = emergencyLinks(state.link.household, state.alert?.service)
  return (
    <div className="fallback" role="group" aria-label="Reach help without MTEAS">
      <p className="alert-question">You can contact {EMERGENCY_NUMBER} yourself.</p>
      <div className="fallback-actions">
        <button type="button" className="btn btn--primary" onClick={() => open(links.tel)}>
          <Icon name="action-call" />
          Call {EMERGENCY_NUMBER}
        </button>
        <button type="button" className="btn" onClick={() => open(links.sms)}>
          Text {EMERGENCY_NUMBER}
        </button>
      </div>
      <p className="help">This opens your phone&apos;s own app. You press call or send.</p>
    </div>
  )
}
