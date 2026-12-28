import { useEffect, useRef } from 'react'
import Ring from './Ring.jsx'
import LiveFeedback from './LiveFeedback.jsx'
import AlertStatus from './AlertStatus.jsx'
import { QuestionCard, QuietButton } from './Conversation.jsx'
import { msg } from '../lib/protocol.js'

const WORDS = {
  idle: 'Not listening',
  listening: 'Listening',
  collecting_claps: 'Clap heard',
  waiting_modifier: 'Say the type',
  countdown: 'Alert in',
  sent: 'Alert raised',
  cancelled: 'Cancelled',
}

function LinkPill({ link }) {
  const label =
    link.status === 'linked'
      ? `Linked${link.household ? ` - ${link.household}` : ''}`
      : link.status === 'connecting'
        ? 'Connecting...'
        : `Offline${link.household ? ` - ${link.household}` : ''}`
  return (
    <span className={`pill pill--${link.status}`} role="status">
      <span className="pill-dot" aria-hidden="true" />
      {label}
    </span>
  )
}

export default function Home({ state, send, dispatch }) {
  const { engine, link, spool, question, quiet } = state
  const s = engine.state
  const cancelRef = useRef(null)
  const counting = s === 'countdown'
  const listening = s !== 'idle'
  const alert = counting ? null : state.alert
  // the card already says what happened; do not repeat it under the ring
  const carded = !!alert && (s === 'sent' || s === 'cancelled')
  const open = counting || (!!alert && ['sending', 'queued', 'sent', 'accepted', 'escalated'].includes(alert.status))

  // Put focus on CANCEL when a countdown starts, so Space/Enter cancels natively.
  useEffect(() => {
    const a = document.activeElement
    if (counting && cancelRef.current && !(a && ['INPUT', 'TEXTAREA', 'SELECT'].includes(a.tagName))) {
      cancelRef.current.focus()
    }
  }, [counting])

  // After a countdown (CANCEL had focus, lower down) show the outcome and HELP again.
  useEffect(() => {
    if (!counting) window.scrollTo(0, 0)
  }, [counting])

  let tone = 'idle'
  let progress = null
  if (s === 'listening') tone = 'listening'
  else if (s === 'collecting_claps' || s === 'waiting_modifier') {
    tone = 'pending'
    progress = engine.required > 0 ? engine.claps / engine.required : null
    if (s === 'waiting_modifier') progress = 1
  } else if (counting) {
    tone = 'alert'
    progress = engine.countdown_total ? (engine.countdown ?? 0) / engine.countdown_total : 1
  } else if (s === 'sent') tone = 'alert'
  else if (s === 'cancelled') tone = 'calm'

  let word = WORDS[s] || 'Ready'
  if (s === 'collecting_claps') word = `Clap heard ${engine.claps} of ${engine.required}`
  const sub =
    s === 'sent'
      ? ''
      : s === 'cancelled'
        ? 'No one was alerted.'
        : s === 'waiting_modifier'
          ? 'Say Health, Fire or Police.'
          : s === 'countdown'
            ? 'seconds. Press CANCEL to stop it.'
            : engine.message

  return (
    <section className="home" aria-labelledby="state-word">
      <header className="topline">
        <span className="eyebrow">MTEAS device</span>
        <LinkPill link={link} />
      </header>

      {spool > 0 && (
        <p className="badge badge--spool" role="status">
          Offline - {spool} saved {spool === 1 ? 'message' : 'messages'} will be sent
        </p>
      )}

      {(open || quiet) && <QuietButton quiet={quiet} send={send} />}

      {!counting && <QuestionCard question={question} quiet={quiet} send={send} />}

      {alert && <AlertStatus alert={alert} quiet={quiet} send={send} onClose={() => dispatch({ type: 'ui/close_alert' })} />}

      {!counting && (
        <button type="button" className="btn btn--help" onClick={() => send(msg.button())}>
          HELP
          <span className="btn-hint">Press for help, or key H</span>
        </button>
      )}

      <Ring tone={tone} progress={progress}>
        {counting ? (
          <span className="numeral" aria-hidden="true">
            {engine.countdown ?? ''}
          </span>
        ) : (
          <span className={`ring-glyph ring-glyph--${s}`} aria-hidden="true" />
        )}
      </Ring>

      <h1 id="state-word" className={carded ? 'sr-only' : `state-word state-word--${tone}`}>
        {word}
        {counting && <span className="sr-only"> {engine.countdown} seconds</span>}
      </h1>
      {!carded && <p className="muted sub">{sub}</p>}
      <div className="sr-only" aria-live={quiet ? 'off' : 'assertive'}>
        {counting ? `Alert in ${engine.countdown} seconds. Press cancel to stop.` : ''}
      </div>
      <div className="sr-only" aria-live={quiet ? 'off' : 'polite'}>
        {!counting && !carded ? `${word}. ${sub}` : ''}
      </div>

      <LiveFeedback state={state} />

      <div className="actions">
        <button
          ref={cancelRef}
          type="button"
          className={counting ? 'btn btn--cancel' : 'btn btn--outline btn--wide'}
          // a double tap on HELP must not land on CANCEL and undo the alert
          onClick={(e) => e.detail > 1 || send(msg.cancel())}
          onKeyDown={(e) => e.repeat && e.preventDefault()}
        >
          CANCEL
          {counting && <span className="btn-hint">Esc or Space</span>}
        </button>
        {listening ? (
          <button type="button" className="btn btn--outline" onClick={() => send(msg.stop())}>
            Stop listening
          </button>
        ) : (
          <button type="button" className="btn btn--primary" onClick={() => send(msg.start())}>
            Start listening
          </button>
        )}
      </div>
    </section>
  )
}
