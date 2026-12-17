import { useState } from 'react'
import { msg } from '../lib/protocol.js'
import { TextField, Stepper } from './Controls.jsx'

export default function DevPanel({ send, state }) {
  const [kw, setKw] = useState('help me')
  const [claps, setClaps] = useState(2)
  const [mod, setMod] = useState('health')
  return (
    <section aria-labelledby="dev-title">
      <p className="eyebrow">Developer</p>
      <h1 id="dev-title">Inject input</h1>
      <p className="muted">Drive the engine without a microphone. Current state: <span className="mono">{state.engine.state}</span></p>
      <div className="actions actions--row">
        <button type="button" className="btn btn--primary" onClick={() => send(msg.simulate())}>
          Auto-run full flow
        </button>
      </div>
      <fieldset className="group">
        <legend className="group-title">Keyword</legend>
        <TextField label="Phrase" value={kw} onChange={(e) => setKw(e.target.value)} />
        <button type="button" className="btn btn--outline" onClick={() => send(msg.injectKeyword(kw))}>Inject keyword</button>
      </fieldset>
      <fieldset className="group">
        <legend className="group-title">Claps</legend>
        <Stepper label="Claps" value={claps} min={1} max={5} onChange={setClaps} />
        <button type="button" className="btn btn--outline" onClick={() => send(msg.injectClaps(claps))}>Inject claps</button>
      </fieldset>
      <fieldset className="group">
        <legend className="group-title">Modifier</legend>
        <TextField label="Phrase" value={mod} onChange={(e) => setMod(e.target.value)} />
        <button type="button" className="btn btn--outline" onClick={() => send(msg.injectModifier(mod))}>Inject modifier</button>
      </fieldset>
    </section>
  )
}
