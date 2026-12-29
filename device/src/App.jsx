import { useEffect, useState } from 'react'
import { useEngine } from './useEngine.js'
import { needsSetup } from './lib/reducer.js'
import { msg } from './lib/protocol.js'
import Icon from './components/Icon.jsx'
import Home from './components/Home.jsx'
import Timeline from './components/Timeline.jsx'
import Settings from './components/Settings.jsx'
import People from './components/People.jsx'
import DevPanel from './components/DevPanel.jsx'
import Wizard from './components/Wizard.jsx'
import Unreachable from './components/Unreachable.jsx'
import ListeningSign from './components/ListeningSign.jsx'
import HelpButton from './components/HelpButton.jsx'
import { PracticeSign } from './components/Practice.jsx'

const isTextTarget = (el) =>
  !!el && (['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName) || el.isContentEditable)

export default function App() {
  const { state, dispatch, send, retryNow, retryAt, url } = useEngine()
  const [tab, setTab] = useState('home')
  const [dev, setDev] = useState(() => new URLSearchParams(window.location.search).get('dev') === '1')
  const [wizardOpen, setWizardOpen] = useState(false)
  const [setupSkipped, setSetupSkipped] = useState(false)

  const inCountdown = state.engine.state === 'countdown' && state.conn === 'open'

  // Escape / Space cancels during the countdown, but never while typing.
  useEffect(() => {
    if (!inCountdown) return undefined
    let swallowKeyup = false
    const down = (e) => {
      if (isTextTarget(e.target)) return
      if (e.key === 'Escape' || e.key === ' ') {
        e.preventDefault()
        if (e.key === ' ') swallowKeyup = true
        if (!e.repeat) send({ type: 'cancel' })
      }
    }
    const up = (e) => {
      if (e.key === ' ' && swallowKeyup) {
        e.preventDefault()
        swallowKeyup = false
      }
    }
    window.addEventListener('keydown', down)
    window.addEventListener('keyup', up)
    return () => {
      window.removeEventListener('keydown', down)
      window.removeEventListener('keyup', up)
    }
  }, [inCountdown, send])

  // a question, a countdown or someone else closing the alert must be seen: come back to Home
  const asking = state.question?.q
  const closedByOthers = !!state.alert?.byOthers
  useEffect(() => {
    if (asking || inCountdown || closedByOthers) setTab('home')
  }, [asking, inCountdown, closedByOthers])

  // H = the HELP button, never while typing
  // In practice a tap on H rehearses and holding it is real, like the HELP button.
  const connected = state.conn === 'open'
  const practising = !!state.practice
  useEffect(() => {
    if (!connected) return undefined
    let held = null // the running "hold" timer
    const isH = (e) => e.key === 'h' || e.key === 'H'
    const press = (opts) => {
      send(msg.button(undefined, opts))
      setTab('home')
    }
    const down = (e) => {
      if (isTextTarget(e.target) || e.repeat || e.ctrlKey || e.metaKey || e.altKey || !isH(e)) return
      if (!practising) return press()
      clearTimeout(held)
      held = setTimeout(() => {
        held = null
        press({ real: true })
      }, 2000)
    }
    const up = (e) => {
      if (!isH(e) || !held) return
      clearTimeout(held)
      held = null
      press()
    }
    window.addEventListener('keydown', down)
    window.addEventListener('keyup', up)
    return () => {
      clearTimeout(held)
      window.removeEventListener('keydown', down)
      window.removeEventListener('keyup', up)
    }
  }, [connected, practising, send])

  // shown above every screen: setup, settings, anything
  const sign = (
    <>
      {state.listening && <ListeningSign session={state.listening} send={send} />}
      {state.practice && <PracticeSign practice={state.practice} send={send} />}
    </>
  )

  const firstRun = state.conn === 'open' && needsSetup(state.config) && !setupSkipped
  const showWizard = wizardOpen || firstRun

  if (state.conn !== 'open') {
    return <Unreachable conn={state.conn} retryAt={retryAt} url={url} onRetry={retryNow} />
  }

  if (showWizard) {
    return (
      <>
        {sign}
        <Wizard
          state={state}
          dispatch={dispatch}
          send={send}
          onClose={() => {
            setWizardOpen(false)
            setSetupSkipped(true)
          }}
        />
      </>
    )
  }

  const tabs = [
    ['home', 'Home', 'place-home'],
    ['timeline', 'Timeline', 'state-no-answer'],
    ['people', 'People', 'people'],
    ['settings', 'Settings', 'nav-settings'],
    ...(dev ? [['dev', 'Developer', 'state-test']] : []),
  ]
  const current = tabs.some(([k]) => k === tab) ? tab : 'home'

  return (
    <div className={`shell${practising ? ' shell--practice' : ''}`}>
      {sign}
      <main className="main" id="main">
        {current === 'home' && <Home state={state} send={send} dispatch={dispatch} />}
        {current === 'timeline' && <Timeline events={state.events} />}
        {current === 'people' && <People people={state.people} send={send} />}
        {current === 'settings' && (
          <Settings
            state={state}
            send={send}
            onRunWizard={() => setWizardOpen(true)}
            dev={dev}
            onToggleDev={() => setDev((d) => !d)}
          />
        )}
        {current === 'dev' && <DevPanel send={send} state={state} />}
      </main>
      {/* Home has its own HELP button; every other screen gets this one */}
      {current !== 'home' && (
        <div className="help-bar">
          <HelpButton practice={practising} send={send} onSent={() => setTab('home')} />
        </div>
      )}
      <nav className="tabs" aria-label="Screens">
        {tabs.map(([k, label, icon]) => (
          <button
            key={k}
            type="button"
            className="tab"
            aria-current={current === k ? 'page' : undefined}
            onClick={() => setTab(k)}
          >
            <Icon name={icon} />
            {label}
          </button>
        ))}
      </nav>
    </div>
  )
}
