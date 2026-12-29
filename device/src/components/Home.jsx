import { useEffect, useRef } from 'react'
import LiveFeedback, { ClapDots } from './LiveFeedback.jsx'
import AlertStatus from './AlertStatus.jsx'
import Countdown from './Countdown.jsx'
import Icon from './Icon.jsx'
import ServiceTiles from './ServiceTiles.jsx'
import StatePanel from './StatePanel.jsx'
import { QuestionCard, QuietButton } from './Conversation.jsx'
import HelpButton from './HelpButton.jsx'
import SilentHelp from './SilentHelp.jsx'
import { PracticeStart } from './Practice.jsx'
import { homePanel } from '../lib/homeView.js'
import { msg } from '../lib/protocol.js'

const LINK_WORDS = { linked: 'Linked', connecting: 'Connecting...', offline: 'Offline' }

function TopBar({ link }) {
  return (
    <header className="topbar">
      <span className="household">
        <Icon name="place-home" />
        {link.household || 'MTEAS device'}
      </span>
      <span className={`link link--${link.status}`} role="status">
        <Icon name={link.status === 'linked' ? 'link-online' : 'state-saved-offline'} />
        {LINK_WORDS[link.status]}
      </span>
    </header>
  )
}

export default function Home({ state, send, dispatch }) {
  const { engine, link, spool, quiet, mic, practice, attempt } = state
  const question = practice ? null : state.question
  const s = engine.state
  const stopRef = useRef(null)
  const counting = s === 'countdown'
  const listening = s !== 'idle'
  const alert = counting || practice ? null : state.alert
  // the card takes the place of the panel, unless a new attempt is being heard
  const carded = !!alert && !attempt && s !== 'collecting_claps' && s !== 'waiting_modifier'
  const open = counting || (!!alert && ['sending', 'queued', 'sent', 'accepted', 'escalated'].includes(alert.status))

  // Put focus on STOP when a countdown starts, so Space/Enter cancels natively.
  useEffect(() => {
    const a = document.activeElement
    if (counting && stopRef.current && !(a && ['INPUT', 'TEXTAREA', 'SELECT'].includes(a.tagName))) {
      stopRef.current.focus({ preventScroll: true })
    }
    window.scrollTo(0, 0)
  }, [counting])

  const quietButton = (open || quiet) && <QuietButton quiet={quiet} send={send} />
  const panel = homePanel(engine, mic, attempt, practice)
  const watching = !!state.watch && state.watch.state !== 'off'

  return (
    <section className="home" aria-labelledby="state-word">
      <TopBar link={link} />

      {spool > 0 && (
        <p className="badge badge--spool" role="status">
          <Icon name="state-saved-offline" />
          Offline - {spool} saved {spool === 1 ? 'message' : 'messages'} will be sent
        </p>
      )}

      <div className={counting ? 'home-count' : 'home-grid'}>
        {counting ? (
          <>
            <Countdown ref={stopRef} engine={engine} quiet={quiet} practice={!!practice} send={send} />
            {quietButton}
          </>
        ) : (
          <>
            <div className="home-state">
              {alert && (
                <AlertStatus alert={alert} locked={alert.source === 'door' && watching && state.watch.pin} quiet={quiet} send={send} onClose={() => dispatch({ type: 'ui/close_alert' })} />
              )}
              {carded ? (
                <h1 id="state-word" className="sr-only">
                  {panel.title}
                </h1>
              ) : (
                <StatePanel {...panel} quiet={quiet}>
                  {s === 'collecting_claps' && <ClapDots engine={engine} />}
                </StatePanel>
              )}
              {quietButton}
            </div>
            <div className="home-act">
              {/* while a question is open its answers are the only choices named after services */}
              {question ? <QuestionCard question={question} quiet={quiet} send={send} /> : <ServiceTiles send={send} />}
              <HelpButton practice={!!practice} send={send} hint="Press for help, or key H" />
            </div>
            {/* beside the state on a wide screen; after the signs on a narrow one */}
            {!open && !question && <SilentHelp practice={!!practice} send={send} />}
          </>
        )}
        <div className="home-extra">
          <LiveFeedback state={state} />
          {!counting && (
            <button type="button" className="btn" onClick={() => send(listening ? msg.stop() : msg.start())}>
              {listening ? 'Stop listening' : 'Start listening'}
            </button>
          )}
          {!counting && !open && !practice && !watching && <PracticeStart send={send} />}
        </div>
      </div>
    </section>
  )
}
