import { useState } from 'react'
import { HELP_THRICE } from '../lib/alertText.js'

// Turning it on asks first, with the false alarm risk on screen. Turning it off is one press.
export default function HelpThrice({ on, onChange }) {
  const [asking, setAsking] = useState(false)
  return (
    <>
      <p className="help">{HELP_THRICE.explain}</p>
      {asking && !on ? (
        <div className="alert-confirm" role="group" aria-label={HELP_THRICE.title}>
          <p className="alert-question">{HELP_THRICE.risk}</p>
          <button
            type="button"
            className="btn"
            onClick={() => {
              setAsking(false)
              onChange(true)
            }}
          >
            {HELP_THRICE.confirm}
          </button>
          <button type="button" className="btn" onClick={() => setAsking(false)}>
            {HELP_THRICE.cancel}
          </button>
        </div>
      ) : (
        <>
          <button
            type="button"
            className={`btn${on ? ' btn--primary' : ''}`}
            aria-pressed={on}
            onClick={() => (on ? onChange(false) : setAsking(true))}
          >
            {on ? HELP_THRICE.on : HELP_THRICE.off}
          </button>
          {on && <p className="help">{HELP_THRICE.risk}</p>}
        </>
      )}
    </>
  )
}
