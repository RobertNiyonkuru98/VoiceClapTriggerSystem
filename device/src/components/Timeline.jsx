import { eventSentence, formatTime } from '../lib/sentences.js'
import Icon from './Icon.jsx'

const ICONS = {
  keyword: 'action-hear',
  heard: 'action-hear',
  clap: 'state-clap',
  modifier: 'state-choose-service',
  activation: 'state-stop',
  cancelled: 'state-cancelled',
  sent: 'state-sending',
  error: 'state-failed',
}

export default function Timeline({ events }) {
  return (
    <section aria-labelledby="tl-title">
      <p className="eyebrow">Event timeline</p>
      <h1 id="tl-title">What the device heard</h1>
      {events.length === 0 ? (
        <p className="muted empty">
          <Icon name="state-empty" />
          Nothing yet. Events appear here as they happen.</p>
      ) : (
        <ol className="timeline">
          {events.map((ev) => (
            <li key={ev.id} className={`tl-item tl-item--${ev.kind}`}>
              <Icon name={ICONS[ev.kind] || 'state-empty'} className="step-square" />
              <time className="tl-time">{formatTime(ev.ts)}</time>
              <span className="tl-text">{eventSentence(ev)}</span>
            </li>
          ))}
        </ol>
      )}
      <p className="end-of">
        End of - {events.length} of {events.length}
      </p>
    </section>
  )
}
