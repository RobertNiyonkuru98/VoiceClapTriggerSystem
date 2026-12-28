import Icon from './Icon'
import { serviceOf, SERVICE_NAMES } from './services'

// A service sign. `word` shows the name beside it; leave it off only where the
// name is already written next to the sign.
export default function ServiceSign({ category, word = false, className = '' }) {
  const service = serviceOf(category)
  return (
    <span className={`sign ${className}`}>
      <Icon name={service ? `service-${service}` : 'place-home'} />
      {word && <span>{service ? SERVICE_NAMES[service] : 'Unsorted'}</span>}
    </span>
  )
}
