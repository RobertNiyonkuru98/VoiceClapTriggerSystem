import { useEffect, useState } from 'react'
import { statusNotices } from '../lib/alertText.js'
import Icon from './Icon.jsx'

// Connection and power: picture first, words second. The device speaks them too.
// compact: during a countdown STOP must stay on the screen
export default function StatusNotices({ connection, power, quiet, compact }) {
  const [now, setNow] = useState(() => Date.now())
  const restoring = !!(connection?.restoredAt || power?.restoredAt)
  useEffect(() => {
    setNow(Date.now())
    if (!restoring) return undefined
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(t)
  }, [restoring, connection, power])
  const notices = statusNotices(connection, power, now)
  // the live region is always there, so that a new warning is read out
  return (
    <div className={`notices${compact ? ' notices--compact' : ''}`} role="status" aria-live={quiet ? 'off' : 'assertive'}>
      {notices.map((n) => (
        <div key={n.key} className={`notice notice--${n.tone}`} data-notice={n.key}>
          <Icon name={n.icon} />
          <p>
            <strong>{n.title}</strong>
            {n.line && <span>{n.line}</span>}
          </p>
        </div>
      ))}
    </div>
  )
}
