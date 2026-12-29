import { helpersText } from '../lib/alertText.js'
import Icon from './Icon.jsx'

// Who was messaged about this alert, and who says they are coming. Never a responder.
export default function Helpers({ alert, quiet }) {
  const people = alert.people
  if (!people || !['sent', 'accepted', 'escalated'].includes(alert.status)) return null
  return (
    <div className="helpers" role="status" aria-live={quiet ? 'off' : 'polite'} aria-label="People near you">
      {people.going.map((p) => (
        <p className="helper" key={p.id}>
          <Icon name="people" />
          <span>
            {helpersText.going(p.name)}
            <span>
              {helpersText.kind[p.kind]}. {helpersText.unofficial}
            </span>
          </span>
        </p>
      ))}
      <p className="help">{helpersText.told(people.told, people.simulated)}</p>
    </div>
  )
}
