import { useState } from 'react'
import { alertText, canMarkFalse } from '../lib/alertText.js'
import { alertSteps } from '../lib/homeView.js'
import { msg } from '../lib/protocol.js'
import Icon from './Icon.jsx'
import ServiceSign from './ServiceSign.jsx'
import StateArt from './StateArt.jsx'
import StepRow from './StepRow.jsx'
import Helpers from './Helpers.jsx'

export default function AlertStatus({ alert, send, onClose, quiet, locked }) {
  const [confirming, setConfirming] = useState(false)
  const t = alertText(alert)
  if (!t) return null
  const steps = alertSteps(alert)
  return (
    <div className="alert-card" data-status={alert.status}>
      <div className={`panel panel--${alert.status}`}>
        <StateArt name={t.icon} />
        {/* quiet: a screen reader must not speak either */}
        <div role="status" aria-live={quiet ? 'off' : 'assertive'}>
          {alert.status === 'accepted' && <p className="state-word">Help is coming</p>}
          <p className="alert-line">{t.line}</p>
        </div>
        {alert.service && <ServiceSign service={alert.service} className="sign--panel" />}
      </div>
      <Helpers alert={alert} quiet={quiet} />
      {steps.length > 0 && (
        <ol className="step-rows" aria-label="Alert steps">
          {steps.map((s) => (
            <StepRow key={s.text} icon={s.icon} unit={s.unit}>
              {s.text}
            </StepRow>
          ))}
        </ol>
      )}
      {locked && canMarkFalse(alert) && <p className="alert-question">To call it off, turn off the watch first.</p>}
      {alert.falseAlarmFailed && canMarkFalse(alert) && !locked && (
        <p className="alert-question" role={quiet ? undefined : 'alert'}>
          Could not mark it. Your alert is still open.
        </p>
      )}
      {canMarkFalse(alert) && !locked &&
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
            <button type="button" className="btn" onClick={() => setConfirming(false)}>
              No, keep the alert
            </button>
          </div>
        ) : (
          <button type="button" className="btn" onClick={() => setConfirming(true)}>
            <Icon name="state-false-alarm" />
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
