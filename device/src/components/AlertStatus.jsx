import { useState } from 'react'
import { alertText, canMarkFalse } from '../lib/alertText.js'
import { msg } from '../lib/protocol.js'

// Simple line icons: each status has its own shape, so it reads without colour.
const ICONS = {
  send: 'M6 24h32M26 12l12 12-12 12',
  nolink: 'M8 20q16-14 32 0M15 29q9-8 18 0M24 37v1M8 8l32 32',
  warn: 'M24 6l20 36H4zM24 19v10M24 35v1',
  inbox: 'M6 26l7-16h22l7 16v14H6zM6 26h11l3 6h8l3-6h11',
  clock: 'M24 5a19 19 0 1 0 .1 0M24 13v12l8 5',
  check: 'M8 26l11 11 21-24',
  closed: 'M10 22h28v20H10zM16 22v-7a8 8 0 0 1 16 0v7',
  cross: 'M11 11l26 26M37 11L11 37',
}

export default function AlertStatus({ alert, send, onClose }) {
  const [confirming, setConfirming] = useState(false)
  const t = alertText(alert)
  if (!t) return null
  return (
    <div className={`alert-card alert-card--${t.tone}`} data-status={alert.status}>
      <svg viewBox="0 0 48 48" className="alert-icon" aria-hidden="true">
        <path d={ICONS[t.icon]} />
      </svg>
      <p className="alert-line" role="status" aria-live="assertive">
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
