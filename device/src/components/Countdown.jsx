import { forwardRef } from 'react'
import { msg } from '../lib/protocol.js'
import Icon from './Icon.jsx'
import ServiceSign from './ServiceSign.jsx'
import { SERVICE_NAMES } from '../lib/services.js'

// The cancel window. STOP is the only control here that stops it.
const Countdown = forwardRef(function Countdown({ engine, quiet, send }, stopRef) {
  const { countdown, countdown_total: total, service } = engine
  const left = total ? Math.min(1, Math.max(0, (countdown ?? 0) / total)) : 1
  return (
    <div className="countdown">
      <div className="count-box">
        {service ? (
          <ServiceSign service={service} className="sign--count" />
        ) : (
          <span className="sign sign--count">
            <Icon name="action-call" />
            <span className="sign-word">Help</span>
          </span>
        )}
        <h1 id="state-word" className="count-title">
          Sending in<span className="sr-only"> {countdown} seconds</span>
        </h1>
        <span className="numeral" aria-hidden="true">
          {countdown ?? ''}
        </span>
        <p className="count-title">seconds. Press STOP.</p>
        <div className="count-bar" aria-hidden="true">
          <div style={{ width: `${left * 100}%` }} />
        </div>
      </div>
      <button
        ref={stopRef}
        type="button"
        className="btn btn--stop"
        // a double tap on HELP or a sign must not land on STOP and undo the alert
        onClick={(e) => e.detail > 1 || send(msg.cancel())}
        onKeyDown={(e) => e.repeat && e.preventDefault()}
      >
        <Icon name="state-stop" />
        STOP
        <span className="btn-hint">Esc or Space</span>
      </button>
      <div className="sr-only" aria-live={quiet ? 'off' : 'assertive'}>
        {`${service ? `${SERVICE_NAMES[service]}. ` : ''}Sending in ${countdown} seconds. Press STOP.`}
      </div>
    </div>
  )
})

export default Countdown
