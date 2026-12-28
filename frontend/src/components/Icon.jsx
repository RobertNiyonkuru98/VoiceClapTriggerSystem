import { iconMarkup } from './iconMarkup'

export default function Icon({ name, className = '' }) {
  return <span className={`icon ${className}`} data-icon={name} dangerouslySetInnerHTML={{ __html: iconMarkup(name) }} />
}
