import { unitService } from '../lib/services.js'
import Icon from './Icon.jsx'

// One step: a square icon (or the sign of the service that answered) and words.
export default function StepRow({ icon, unit, children }) {
  const service = unitService(unit)
  return (
    <li className="step-row">
      {service ? (
        <Icon name={`service-${service}`} className="step-sign" />
      ) : (
        <Icon name={icon} className="step-square" />
      )}
      <span className="step-text">{children}</span>
    </li>
  )
}
