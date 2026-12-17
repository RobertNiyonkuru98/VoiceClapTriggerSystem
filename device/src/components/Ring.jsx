// Listening ring. Clay = live countdown, amber = pending (claps/modifier), green = calm.
const R = 120
const C = 2 * Math.PI * R

export default function Ring({ tone, progress, children }) {
  const p = progress == null ? null : Math.min(1, Math.max(0, progress))
  return (
    <div className={`ring ring--${tone}`}>
      <svg viewBox="0 0 280 280" className="ring-svg" aria-hidden="true">
        <circle cx="140" cy="140" r={R} className="ring-track" />
        {p !== null && (
          <circle
            cx="140"
            cy="140"
            r={R}
            className="ring-arc"
            strokeDasharray={C}
            strokeDashoffset={C * (1 - p)}
            transform="rotate(-90 140 140)"
          />
        )}
        {p === null && tone === 'listening' && <circle cx="140" cy="140" r={R} className="ring-pulse" />}
      </svg>
      <div className="ring-inner">{children}</div>
    </div>
  )
}
