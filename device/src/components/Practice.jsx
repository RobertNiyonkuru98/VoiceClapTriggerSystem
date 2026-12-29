import { useEffect, useState } from 'react'
import Icon from './Icon.jsx'
import { msg } from '../lib/protocol.js'
import { PRACTICE } from '../lib/alertText.js'

// On every screen while practising, so it can never be mistaken for the real thing.
export function PracticeSign({ practice, send }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 5000)
    return () => clearInterval(t)
  }, [])
  const left = Math.max(1, Math.round((practice.endsAt - now) / 60000))
  return (
    <div className="practice-sign">
      <p className="practice-line" role="status">
        <Icon name="state-test" />
        <span>
          {PRACTICE.sign}
          <span className="btn-hint">{PRACTICE.endsIn(left)}</span>
        </span>
      </p>
      <button type="button" className="btn btn--help practice-real" onClick={() => send(msg.button(undefined, { real: true }))}>
        {PRACTICE.real}
      </button>
      <button type="button" className="btn" onClick={() => send(msg.practice(false))}>
        {PRACTICE.end}
      </button>
    </div>
  )
}

// Starting needs a second press: while practising, HELP does not send.
export function PracticeStart({ send }) {
  const [asking, setAsking] = useState(false)
  if (!asking) {
    return (
      <button type="button" className="btn" onClick={() => setAsking(true)}>
        <Icon name="state-test" />
        {PRACTICE.start}
      </button>
    )
  }
  return (
    <div className="alert-confirm" role="group" aria-label="Confirm practice">
      <p className="alert-question">{PRACTICE.ask}</p>
      <button
        type="button"
        className="btn btn--primary"
        onClick={() => {
          send(msg.practice(true))
          setAsking(false)
        }}
      >
        {PRACTICE.yes}
      </button>
      <button type="button" className="btn" onClick={() => setAsking(false)}>
        {PRACTICE.no}
      </button>
    </div>
  )
}
