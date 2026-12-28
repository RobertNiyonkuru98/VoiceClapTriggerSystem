import { SERVICE_NAMES } from '../lib/services.js'
import Icon from './Icon.jsx'

// A service is always its sign and its word together.
export default function ServiceSign({ service, className = '' }) {
  return (
    <span className={`sign ${className}`}>
      <Icon name={`service-${service}`} />
      <span className="sign-word">{SERVICE_NAMES[service]}</span>
    </span>
  )
}
