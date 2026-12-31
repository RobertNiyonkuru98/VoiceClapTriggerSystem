import { useState } from 'react'
import { Slider, Stepper, TextField } from './Controls.jsx'
import { msg } from '../lib/protocol.js'
import { HELP_THRICE, LISTENING } from '../lib/alertText.js'
import HelpThrice from './HelpThrice.jsx'

function Group({ title, children }) {
  return (
    <fieldset className="group">
      <legend className="group-title">{title}</legend>
      {children}
    </fieldset>
  )
}

function Form({ config, send }) {
  const [d, setD] = useState({
    keyword: config.keyword ?? '',
    required_claps: config.required_claps ?? 2,
    clap_window: config.clap_window ?? 3,
    modifier_window: config.modifier_window ?? 5,
    countdown_seconds: config.countdown_seconds ?? 8,
    quiet_alerts: config.quiet_alerts === true,
    engine: config.engine ?? '',
    channel: config.channel ?? '',
    backend_url: config.backend_url ?? '',
  })
  const [token, setToken] = useState('')
  const [saved, setSaved] = useState(false)
  const set = (k) => (v) => {
    setSaved(false)
    setD((p) => ({ ...p, [k]: v }))
  }

  const save = () => {
    const cfg = { ...d }
    if (token) cfg.device_token = token // write-only: never read back
    send(msg.setConfig(cfg))
    send(msg.getConfig())
    setToken('')
    setSaved(true)
  }

  return (
    <>
      <Group title="Trigger">
        <TextField label="Keyword" value={d.keyword} onChange={(e) => set('keyword')(e.target.value)} help="The word the device listens for first." />
        <Stepper label="Claps required" value={d.required_claps} min={1} max={5} onChange={set('required_claps')} help="How many claps follow the keyword." />
        <TextField label="Speech engine" value={d.engine} onChange={(e) => set('engine')(e.target.value)} mono help="vosk: offline, audio stays on this device. google: everything heard while listening is sent to Google." />
      </Group>
      <Group title="Timing">
        <Slider label="Clap window" value={d.clap_window} min={1} max={10} step={0.5} unit=" s" onChange={set('clap_window')} help="Time allowed to finish the claps." />
        <Slider label="Modifier window" value={d.modifier_window} min={1} max={15} step={0.5} unit=" s" onChange={set('modifier_window')} help="Time allowed to say Health, Fire or Police." />
        <Stepper label="Countdown" value={d.countdown_seconds} min={3} max={30} unit=" s" onChange={set('countdown_seconds')} help="Seconds you have to cancel before the alert leaves the device." />
      </Group>
      <Group title="Quiet mode">
        <button type="button" className={`btn${d.quiet_alerts ? ' btn--primary' : ''}`} aria-pressed={d.quiet_alerts} onClick={() => set('quiet_alerts')(!d.quiet_alerts)}>
          {d.quiet_alerts ? 'Quiet alerts: on' : 'Quiet alerts: off'}
        </button>
        <p className="help">Alerts show on the screen only: no speech, and no listening while an alert is open. Save to apply.</p>
      </Group>
      <Group title="Dispatch">
        <TextField label="Channel" value={d.channel} onChange={(e) => set('channel')(e.target.value)} mono />
        <TextField label="Backend URL" type="url" value={d.backend_url} onChange={(e) => set('backend_url')(e.target.value)} mono />
        <TextField
          label="Device token"
          type="password"
          autoComplete="off"
          spellCheck={false}
          mono
          value={token}
          placeholder={config.device_token_masked || 'not set'}
          onChange={(e) => {
            setSaved(false)
            setToken(e.target.value)
          }}
          help="Write-only. Leave empty to keep the current token."
        />
      </Group>
      <div className="actions actions--row">
        <button type="button" className="btn btn--primary" onClick={save}>
          Save settings
        </button>
        <span className="muted" role="status">{saved ? 'Saved' : ''}</span>
      </div>
    </>
  )
}

// Applies at once, not with "Save": turning it off must never wait.
function Listening({ on, send }) {
  return (
    <Group title={LISTENING.title}>
      <button type="button" className={`btn${on ? ' btn--primary' : ''}`} aria-pressed={on} onClick={() => send(msg.setConfig({ live_listening: !on }))}>
        {on ? LISTENING.on : LISTENING.off}
      </button>
      <p className="help">{LISTENING.explain}</p>
    </Group>
  )
}

export default function Settings({ state, send, onRunWizard, dev, onToggleDev }) {
  const { config } = state
  return (
    <section aria-labelledby="set-title">
      <p className="eyebrow">Settings</p>
      <h1 id="set-title">Device settings</h1>
      {config ? (
        <>
          <Group title={HELP_THRICE.title}>
            <HelpThrice on={config.help_three_times === true} onChange={(v) => send(msg.setConfig({ help_three_times: v }))} />
            {config.keyword !== 'help' && <p className="help">Here the word to say is your keyword, {config.keyword}.</p>}
          </Group>
          <Listening on={config.live_listening === true} send={send} />
          <Form key={JSON.stringify({ ...config })} config={config} send={send} />
        </>
      ) : (
        <p className="muted">Waiting for the device configuration...</p>
      )}
      <fieldset className="group">
        <legend className="group-title">Maintenance</legend>
        <div className="actions actions--row">
          <button type="button" className="btn" onClick={onRunWizard}>
            Run setup again
          </button>
          <button type="button" className="btn" aria-pressed={dev} onClick={onToggleDev}>
            {dev ? 'Hide developer panel' : 'Show developer panel'}
          </button>
        </div>
      </fieldset>
    </section>
  )
}
