import { useEffect, useState } from 'react'
import { Stepper, TextField } from './Controls.jsx'
import { msg } from '../lib/protocol.js'
import { LISTENING } from '../lib/alertText.js'
import Icon from './Icon.jsx'

const STEPS = ['Link', 'Microphone', 'Trigger', 'Test']

export default function Wizard({ state, dispatch, send, onClose }) {
  const cfg = state.config || {}
  const [step, setStep] = useState(0)
  const [url, setUrl] = useState(cfg.backend_url || '')
  const [token, setToken] = useState('')
  const [mic, setMic] = useState('')
  const [keyword, setKeyword] = useState(cfg.keyword || '')
  const [claps, setClaps] = useState(cfg.required_claps || 2)
  const [countdown, setCountdown] = useState(cfg.countdown_seconds || 8)
  const [listen, setListen] = useState(cfg.live_listening === true)
  const [checking, setChecking] = useState(false)
  const [testing, setTesting] = useState(false)
  const { linkResult, mics, calibration, level, testResult } = state

  useEffect(() => {
    dispatch({ type: 'ui/clear_link_result' })
    dispatch({ type: 'ui/clear_test_result' })
    dispatch({ type: 'ui/calibration_reset' })
    return () => setToken('')
  }, [dispatch])

  useEffect(() => {
    if (step === 1 && mics === null) send(msg.listMics())
  }, [step, mics, send])

  useEffect(() => {
    if (mics && mics.length && !mic) setMic(mics[0].id)
  }, [mics, mic])

  useEffect(() => { if (linkResult) setChecking(false) }, [linkResult])
  useEffect(() => { if (testResult) setTesting(false) }, [testResult])

  const calibrating = calibration.status === 'started'

  const finish = () => {
    const c = { keyword, required_claps: claps, countdown_seconds: countdown, live_listening: listen }
    if (url) c.backend_url = url
    if (token) c.device_token = token
    if (mic) c.mic = mic
    send(msg.setConfig(c))
    send(msg.getConfig())
    setToken('')
    onClose()
  }

  return (
    <div className="shell wizard">
      <main className="main" id="main">
        <header className="topline">
          <span className="eyebrow">First-time setup - step {step + 1} of {STEPS.length}</span>
          <button type="button" className="btn btn--text" onClick={onClose}>Skip setup</button>
        </header>
        <ol className="steps" aria-label="Setup progress">
          {STEPS.map((s, i) => (
            <li key={s} className="step" aria-current={i === step ? 'step' : undefined} data-done={i < step}>{s}</li>
          ))}
        </ol>

        {step === 0 && (
          <section aria-labelledby="w-title">
            <h1 id="w-title">Link this device to your household</h1>
            <p className="muted">Enter the address of the MTEAS service and the device token from your household page. The token is only used to check the link and is never shown again.</p>
            <TextField label="Backend URL" type="url" mono value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://..." />
            <TextField label="Device token" type="password" autoComplete="off" spellCheck={false} mono value={token} onChange={(e) => setToken(e.target.value)} />
            <div className="actions actions--row">
              <button
                type="button"
                className="btn btn--primary"
                disabled={!url || !token || checking}
                onClick={() => {
                  dispatch({ type: 'ui/clear_link_result' })
                  setChecking(true)
                  send(msg.linkCheck(url, token))
                }}
              >
                {checking ? 'Checking...' : 'Check link'}
              </button>
            </div>
            <div role="status" aria-live="polite" className="result">
              {linkResult?.ok && <p className="ok-line">Linked as {linkResult.household || 'your household'}</p>}
              {linkResult && !linkResult.ok && <p className="err-line">Could not link: {linkResult.error || 'unknown problem'}</p>}
            </div>
          </section>
        )}

        {step === 1 && (
          <section aria-labelledby="w-title">
            <h1 id="w-title">Choose the microphone</h1>
            <p className="muted">Pick the microphone, then keep the room quiet for a few seconds while the device measures background noise.</p>
            <div className="field">
              <label className="label" htmlFor="mic">Microphone</label>
              <select id="mic" className="input" value={mic} onChange={(e) => setMic(e.target.value)}>
                {mics === null && <option value="">Looking for microphones...</option>}
                {mics && mics.length === 0 && <option value="">No microphone found</option>}
                {mics && mics.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
              </select>
            </div>
            <div className="actions actions--row">
              <button
                type="button"
                className="btn btn--primary"
                disabled={!mic || calibrating}
                onClick={() => {
                  send(msg.setConfig({ mic }))
                  send(msg.calibrate())
                }}
              >
                {calibrating ? 'Listening to the room...' : 'Calibrate quiet room'}
              </button>
              <button type="button" className="btn" onClick={() => send(msg.listMics())}>Refresh list</button>
            </div>
            <div className="meter-wrap">
              <span className="label" id="lvl">Input level</span>
              <div className="meter" role="meter" aria-labelledby="lvl" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(level * 100)}>
                <div className="meter-fill" style={{ width: `${Math.round(level * 100)}%` }} />
              </div>
            </div>
            <div role="status" aria-live="polite" className="result">
              {calibration.status === 'done' && <p className="ok-line">Calibrated. Background noise threshold set to {calibration.threshold ?? 'auto'}.</p>}
              {calibration.status === 'error' && <p className="err-line">Calibration failed. Check the microphone and try again.</p>}
            </div>
          </section>
        )}

        {step === 2 && (
          <section aria-labelledby="w-title">
            <h1 id="w-title">How the alert is triggered</h1>
            <TextField label="Keyword" value={keyword} onChange={(e) => setKeyword(e.target.value)} help="A short phrase you will say first. Pick something you would not say by accident." />
            <Stepper label="Claps required" value={claps} min={1} max={5} onChange={setClaps} help="After the keyword, clap this many times. More claps means fewer false alarms." />
            <Stepper label="Countdown" value={countdown} min={3} max={30} unit=" s" onChange={setCountdown} help="Before anything is sent, the device counts down out loud. Press STOP in this time and nothing is sent." />
            <div className="field">
              <span className="label">{LISTENING.title}</span>
              <button type="button" className={`btn${listen ? ' btn--primary' : ''}`} aria-pressed={listen} onClick={() => setListen(!listen)}>
                {listen ? LISTENING.on : LISTENING.off}
              </button>
              <p className="help">{LISTENING.explain}</p>
            </div>
          </section>
        )}

        {step === 3 && (
          <section aria-labelledby="w-title">
            <h1 id="w-title">Dry-run test</h1>
            <p className="muted">This checks the whole path without alerting anyone. No real alert is sent.</p>
            <div className="actions actions--row">
              <button
                type="button"
                className="btn btn--primary"
                disabled={testing}
                onClick={() => {
                  dispatch({ type: 'ui/clear_test_result' })
                  setTesting(true)
                  send(msg.testAlert())
                }}
              >
                {testing ? 'Testing...' : 'Run test'}
              </button>
            </div>
            <div role="status" aria-live="polite" className="result">
              {testResult?.ok && (
                <p className="ok-line test-line">
                  <Icon name="state-test" />
                  Test passed. {testResult.detail}
                </p>
              )}
              {testResult && !testResult.ok && <p className="err-line">Test failed. {testResult.detail}</p>}
            </div>
          </section>
        )}

        <footer className="actions actions--row wizard-nav">
          {step > 0 && <button type="button" className="btn" onClick={() => setStep(step - 1)}>Back</button>}
          {step < STEPS.length - 1 ? (
            <button type="button" className="btn btn--primary" onClick={() => setStep(step + 1)}>
              {step === 0 && !linkResult?.ok ? 'Next without checking' : 'Next'}
            </button>
          ) : (
            <button type="button" className="btn btn--primary" onClick={finish}>Finish setup</button>
          )}
        </footer>
      </main>
    </div>
  )
}
