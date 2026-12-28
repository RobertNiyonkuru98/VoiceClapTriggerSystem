import { useEffect, useState } from 'react'
import {
  clapDots,
  heardLabel,
  heardVisible,
  levelStale,
  levelWord,
  micInfo,
  windowLabel,
  isHearing,
} from '../lib/feedback.js'
import Icon from './Icon.jsx'

// One dot per clap needed, filled as they are heard.
export function ClapDots({ engine }) {
  const dots = clapDots(engine.claps, engine.required)
  return (
    <div className="dots" role="img" aria-label={`${engine.claps} of ${engine.required} claps`}>
      {dots.map((on, i) => (
        <span
          key={on && i === engine.claps - 1 ? `f${engine.claps}` : `d${i}`}
          className={`dot${on ? ' dot--on' : ''}${on && i === engine.claps - 1 ? ' dot--flash' : ''}`}
          aria-hidden="true"
        />
      ))}
    </div>
  )
}

// Observe-only feedback: what the microphone hears and what was recognised.
// Nothing here sends a frame or touches STOP.
export default function LiveFeedback({ state }) {
  const { level, levelMeta, heard, window: win, mic } = state
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 400)
    return () => clearInterval(t)
  }, [])

  const info = micInfo(mic)
  const stale = levelStale(levelMeta, now)
  const shown = stale ? 0 : level
  const pct = Math.round(shown * 100)
  const hearing = !stale && mic.status === 'live' && isHearing(level, levelMeta.threshold)
  const word = levelWord({ mic, level, levelMeta, window: win, now })
  const thr = levelMeta.threshold
  const wlabel = windowLabel(win)
  const hv = heardVisible(heard, now)

  return (
    <div className="feedback" aria-label="Live microphone feedback">
      <div className="feedback-row">
        <span className={`chip chip--${info.tone}`} data-testid="mic-chip">
          <Icon name={info.tone === 'ok' ? 'action-hear' : 'state-not-listening'} />
          {info.label}
        </span>
        {wlabel && (
          <span className="window-label" role="status">
            {wlabel}
          </span>
        )}
      </div>
      {info.help && <p className="muted feedback-help">{info.help}</p>}

      <div className="meter-wrap meter-wrap--home">
        <span className="label" id="home-lvl">
          Microphone level
        </span>
        <div
          className="meter meter--home"
          role="meter"
          aria-labelledby="home-lvl"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={pct}
          aria-valuetext={word}
        >
          <div className={`meter-fill${hearing ? ' meter-fill--hearing' : ''}`} style={{ width: `${pct}%` }} />
          {typeof thr === 'number' && <div className="meter-mark" style={{ left: `${Math.round(thr * 100)}%` }} aria-hidden="true" />}
        </div>
        <p className={`level-word${hearing ? ' level-word--hearing' : ''}`} role="status">
          {word}
        </p>
      </div>

      <p className={`heard${hv ? '' : ' heard--empty'}`} aria-live="polite">
        {hv ? (
          <>
            <span className="muted">Heard </span>
            <q className="heard-text">{heard.text}</q>{' '}
            <span className={`heard-tag heard-tag--${heard.matched ? 'yes' : 'no'}`}>{heardLabel(heard)}</span>
          </>
        ) : (
          '\u00A0'
        )}
      </p>
    </div>
  )
}
