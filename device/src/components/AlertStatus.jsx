import { useState } from 'react'
import { alertText, canMarkFalse } from '../lib/alertText.js'
import { msg } from '../lib/protocol.js'
import Icon from './Icon.jsx'

export default function AlertStatus({ alert, send, onClose, quiet }) {
  const [confirming, setConfirming] = useState(false)
  const t = alertText(alert)
  if (!t) return null
  return (
    <div className={`alert-card alert-card--${t.tone}`} data-status={alert.status}>
      <Icon name={t.icon} />
      {/* quiet: a screen reader must not speak either */}
      <p className="alert-line" role="status" aria-live={quiet ? 'off' : 'assertive'}>
        {t.line}
      </p>
      {canMarkFalse(alert) &&
        (confirming ? (
          <div className="alert-confirm" role="group" aria-label="Confirm false alarm">
            <p className="alert-question">Was it a false alarm?</p>
            <button
              type="button"
              className="btn btn--primary"
              onClick={() => {
                send(msg.falseAlarm())
                setConfirming(false)
              }}
            >
              Yes, false alarm
            </button>
            <button type="button" className="btn btn--outline" onClick={() => setConfirming(false)}>
              No, keep the alert
            </button>
          </div>
        ) : (
          <button type="button" className="btn btn--outline" onClick={() => setConfirming(true)}>
            This was a false alarm
          </button>
        ))}
      {alert.status !== 'sending' && !confirming && (
        <button type="button" className="btn btn--text alert-close" onClick={onClose}>
          Close this message
        </button>
      )}
    </div>
  )
}
