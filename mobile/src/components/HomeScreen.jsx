import AlertStatus from '../../../device/src/components/AlertStatus.jsx'
import Countdown from '../../../device/src/components/Countdown.jsx'
import Icon from '../../../device/src/components/Icon.jsx'
import ServiceTiles from '../../../device/src/components/ServiceTiles.jsx'
import StatePanel from '../../../device/src/components/StatePanel.jsx'
import { QuestionCard, QuietButton } from '../../../device/src/components/Conversation.jsx'
import { msg } from '../../../device/src/lib/protocol.js'
import { Fallback, Warnings } from './Warnings.jsx'

const LINK_WORDS = { linked: 'Linked', connecting: 'Connecting...', offline: 'Offline' }

export default function HomeScreen({ state, voiceOn, helpThrice, send, onClose, open, onSettings }) {
  const { engine, link, alert, question, quiet } = state
  const counting = engine.state === 'countdown'
  const active = counting || (!!alert && ['sending', 'queued', 'sent', 'accepted', 'escalated'].includes(alert.status))

  return (
    <main className="main home" aria-labelledby="state-word">
      <header className="topbar">
        <span className="household">
          <Icon name="place-home" />
          {link.household || 'MTEAS Home'}
        </span>
        <span className={`link link--${link.status}`} role="status">
          <Icon name={link.status === 'linked' ? 'link-online' : 'state-saved-offline'} />
          {LINK_WORDS[link.status]}
        </span>
      </header>
      {counting ? (
        <div className="home-count">
          <Countdown engine={engine} quiet={quiet} send={send} />
        </div>
      ) : (
        <>
          <Warnings state={state} />
          {/* above the alert card: when MTEAS can not reach anyone this must not need scrolling */}
          <Fallback state={state} open={open} />
          {alert ? (
            <>
              <h1 id="state-word" className="sr-only">
                Your alert
              </h1>
              <AlertStatus alert={alert} quiet={quiet} send={send} onClose={onClose} />
            </>
          ) : (
            <StatePanel
              tone="plain"
              icon={voiceOn ? 'state-listening' : 'state-not-listening'}
              title={voiceOn ? 'Voice is on' : 'Not listening'}
              line={
                voiceOn
                  ? `While this app is open: say HELP, then clap 2 times${helpThrice ? ', or say HELP 3 times' : ''}. Or press a sign or HELP.`
                  : 'Press a sign or HELP. Voice and claps can be turned on in "This phone".'
              }
            />
          )}
          {(active || quiet) && <QuietButton quiet={quiet} send={send} />}
          {question ? <QuestionCard question={question} quiet={quiet} send={send} /> : <ServiceTiles send={send} />}
          <button type="button" className="btn btn--text" onClick={onSettings}>
            <Icon name="nav-settings" />
            This phone
          </button>
          {/* last, and stuck to the bottom of the screen: never needs scrolling */}
          <div className="help-dock">
            <button type="button" className="btn btn--help" onClick={() => send(msg.button())}>
              <span className="help-word">
                <Icon name="action-call" />
                HELP
              </span>
            </button>
          </div>
        </>
      )}
    </main>
  )
}
