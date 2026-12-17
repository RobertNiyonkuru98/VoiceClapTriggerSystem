import { eventSentence, formatTime } from '../lib/sentences.js'

export default function Timeline({ events }) {
  return (
    <section aria-labelledby="tl-title">
      <p className="eyebrow">Event timeline</p>
      <h1 id="tl-title">What the device heard</h1>
      {events.length === 0 ? (
        <p className="muted empty">Nothing yet. Events appear here as they happen.</p>
      ) : (
        <ol className="timeline">
          {events.map((ev) => (
            <li key={ev.id} className={`tl-item tl-item--${ev.kind}`}>
              <time className="mono tl-time">{formatTime(ev.ts)}</time>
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
