import { useState } from 'react'
import { msg } from '../lib/protocol.js'
import { DOOR_WORDS, MODE_NAMES, WATCH, noticeText, watchPanel } from '../lib/watchText.js'
import { Stepper } from './Controls.jsx'
import HelpButton from './HelpButton.jsx'
import HoldButton from './HoldButton.jsx'
import Icon from './Icon.jsx'
import StateArt from './StateArt.jsx'
import StatePanel from './StatePanel.jsx'

// Four numbers. Sends nothing until all four are in.
function Keypad({ label, onDone }) {
  const [pin, setPin] = useState('')
  const press = (d) => {
    const next = pin + d
    if (next.length < 4) return setPin(next)
    setPin('')
    onDone(next)
  }
  return (
    <div className="keypad" role="group" aria-label={label}>
      <p className="alert-question">{label}</p>
      <p className="keypad-dots" role="status" aria-label={`${pin.length} of 4 numbers`}>
        {[0, 1, 2, 3].map((i) => (
          <span key={i} className={`dot${i < pin.length ? ' dot--on' : ''}`} />
        ))}
      </p>
      <div className="keypad-keys">
        {['1', '2', '3', '4', '5', '6', '7', '8', '9'].map((d) => (
          <button key={d} type="button" className="btn keypad-key" onClick={() => press(d)}>
            {d}
          </button>
        ))}
        <button type="button" className="btn keypad-key keypad-zero" onClick={() => press('0')}>
          0
        </button>
        <button type="button" className="btn keypad-key" aria-label="Delete a number" onClick={() => setPin(pin.slice(0, -1))}>
          &larr;
        </button>
      </div>
    </div>
  )
}

// Without a PIN: at the door one press (there is no time), otherwise it must be
// held, so a knock does not leave the home unwatched.
function TurnOff({ watch, urgent, send }) {
  if (watch.pin) return <Keypad label={WATCH.pinAsk} onDone={(pin) => send(msg.watchDisarm(pin))} />
  const inside = (hint) => (
    <>
      <Icon name="state-cancelled" />
      <span>
        {WATCH.off}
        <span className="btn-hint">{hint}</span>
      </span>
    </>
  )
  if (urgent) {
    return (
      <button type="button" className="btn btn--stop" onClick={() => send(msg.watchDisarm())}>
        {inside(WATCH.tapHint)}
      </button>
    )
  }
  return (
    <HoldButton className="btn btn--silent" holdMs={1500} onHold={() => send(msg.watchDisarm())}>
      {inside(WATCH.holdHint)}
    </HoldButton>
  )
}

function Refused({ error }) {
  return (
    error && (
      <p className="err-line" role="alert">
        {error}
      </p>
    )
  )
}

function Door({ watch, send }) {
  const d = DOOR_WORDS[watch.door]
  return (
    <div className={`door door--${watch.door}`}>
      <p className="door-state" role="status">
        <Icon name={d.icon} />
        {d.text}
      </p>
      {watch.simulated && (
        <div className="door-demo" role="group" aria-label={WATCH.demo}>
          <span className="chip chip--warn">{WATCH.demo}</span>
          <button type="button" className="btn" onClick={() => send(msg.simDoor(watch.door === 'closed' ? 'open' : 'closed'))}>
            {watch.door === 'closed' ? 'Open the door' : 'Close the door'}
          </button>
          <button type="button" className="btn" disabled={watch.door === 'fault'} onClick={() => send(msg.simDoor('fault'))}>
            Break the sensor
          </button>
        </div>
      )}
    </div>
  )
}

// Shown over everything while the time to turn it off runs.
export function DoorAlarm({ watch, error, send }) {
  const t = watchPanel(watch)
  return (
    <main className="main door-alarm" aria-labelledby="door-title">
      <div className="door-warning">
        <StateArt name={t.icon} />
        <h1 id="door-title" className="count-title">
          {t.title}
        </h1>
        <p className="numeral" aria-hidden="true">
          {watch.secondsLeft ?? ''}
        </p>
        <p className="panel-line">{t.line}</p>
        {/* silent: a screen reader must not speak either */}
        <div className="sr-only" aria-live={watch.silent ? 'off' : 'assertive'}>
          {`Door opened. ${watch.secondsLeft} seconds. ${t.line}`}
        </div>
      </div>
      <div className="door-act">
        <TurnOff watch={watch} urgent send={send} />
        <Refused error={error} />
        <HelpButton send={send} />
      </div>
    </main>
  )
}

// On every other screen while the watch is on.
export function WatchSign({ watch, onOpen }) {
  const t = watchPanel(watch)
  return (
    <div className={`watch-sign watch-sign--${t.tone}`}>
      <p className="watch-line" role="status">
        <Icon name={watch.door === 'closed' ? 'state-watch' : DOOR_WORDS[watch.door].icon} />
        <span>
          {t.title}
          {watch.state !== 'armed' && <span className="btn-hint">{MODE_NAMES[watch.mode]}</span>}
        </span>
      </p>
      <button type="button" className="btn" onClick={onOpen}>
        {WATCH.off}
      </button>
    </div>
  )
}

function Pin({ watch, send }) {
  // null | 'old' | 'new' | 'again'
  const [step, setStep] = useState(null)
  const [draft, setDraft] = useState({})
  const [mismatch, setMismatch] = useState(false)
  const start = (remove) => {
    setMismatch(false)
    setDraft({ remove })
    setStep(watch.pin ? 'old' : 'new')
  }
  const done = (pin) => {
    if (step === 'old') {
      if (!draft.remove) {
        setDraft({ ...draft, old: pin })
        return setStep('new')
      }
      send(msg.watchPin('', pin))
    } else if (step === 'new') {
      setDraft({ ...draft, pin })
      setMismatch(false)
      return setStep('again')
    } else if (pin === draft.pin) {
      send(msg.watchPin(pin, draft.old))
    } else {
      setMismatch(true)
      return setStep('new')
    }
    setStep(null)
  }
  const labels = { old: 'Old PIN', new: 'New PIN', again: 'New PIN again' }
  return (
    <fieldset className="group">
      <legend className="group-title">PIN</legend>
      <p className="help">{watch.pin ? WATCH.pinSet : WATCH.pinNone}</p>
      {mismatch && <p className="err-line">The two PINs were not the same.</p>}
      {step ? (
        <>
          <Keypad key={step} label={labels[step]} onDone={done} />
          <button type="button" className="btn btn--text" onClick={() => setStep(null)}>
            Keep it as it is
          </button>
        </>
      ) : (
        <div className="actions actions--row">
          <button type="button" className="btn" onClick={() => start(false)}>
            {watch.pin ? 'Change PIN' : 'Choose a PIN'}
          </button>
          {watch.pin && (
            <button type="button" className="btn" onClick={() => start(true)}>
              Remove PIN
            </button>
          )}
        </div>
      )}
    </fieldset>
  )
}

export default function Watch({ watch, error, send }) {
  const [silent, setSilent] = useState(false)
  const t = watchPanel(watch)
  const off = watch.state === 'off'
  const notice = noticeText(watch.notice)
  const setDelay = (key) => (v) => send(msg.setConfig({ [key]: v }))
  return (
    <section className="watch" aria-labelledby="state-word">
      <p className="eyebrow">{WATCH.title}</p>
      {notice && (
        <p className="badge" role="status">
          <Icon name="state-failed" />
          {notice}
        </p>
      )}
      <div className="watch-grid">
        <StatePanel {...t} quiet={watch.silent && watch.state !== 'off'} />
        <div className="watch-act">
          {off ? (
            <>
              <button type="button" className="btn watch-choice" onClick={() => send(msg.watchArm('sleeping', silent))}>
                <StateArt name="state-watch-sleeping" />
                <span>
                  {WATCH.sleeping}
                  <span className="btn-hint">{WATCH.sleepingHint}</span>
                </span>
              </button>
              <button type="button" className="btn watch-choice" onClick={() => send(msg.watchArm('away'))}>
                <StateArt name="state-watch-away" />
                <span>
                  {WATCH.away}
                  <span className="btn-hint">{WATCH.awayHint(watch.exitSeconds)}</span>
                </span>
              </button>
              <label className="check">
                <input type="checkbox" checked={silent} onChange={(e) => setSilent(e.target.checked)} />
                <span>
                  {WATCH.silent}
                  <span className="btn-hint">{WATCH.silentHint}</span>
                </span>
              </label>
            </>
          ) : (
            <TurnOff watch={watch} send={send} />
          )}
          <Refused error={error} />
        </div>
      </div>
      <Door watch={watch} send={send} />
      <p className="help">{WATCH.limit}</p>
      {off && (
        <>
          <Pin watch={watch} send={send} />
          <fieldset className="group">
            <legend className="group-title">Times</legend>
            <Stepper label="Time to turn it off" value={watch.entrySeconds} min={10} max={120} step={5} unit=" s" onChange={setDelay('watch_entry_seconds')} />
            <Stepper label="Time to go out" value={watch.exitSeconds} min={10} max={180} step={5} unit=" s" onChange={setDelay('watch_exit_seconds')} />
          </fieldset>
        </>
      )}
    </section>
  )
}
