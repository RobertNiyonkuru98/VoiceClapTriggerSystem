import { useEffect, useState } from 'react'

export default function Unreachable({ conn, retryAt, url, onRetry }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 500)
    return () => clearInterval(t)
  }, [])
  const secs = retryAt ? Math.max(0, Math.ceil((retryAt - now) / 1000)) : null
  return (
    <main className="center-screen" role="alert">
      <div className="ring ring--idle" aria-hidden="true" />
      <h1 className="state-word">{conn === 'connecting' ? 'Connecting' : 'Device engine not reachable'}</h1>
      <p className="muted">
        The screen cannot talk to the listening engine at <span className="mono">{url}</span>.
        Nothing is lost: the screen keeps trying.
      </p>
      <p className="muted" aria-live="polite">
        {conn === 'connecting' ? 'Trying now...' : `Trying again in ${secs ?? '...'} s`}
      </p>
      <button type="button" className="btn btn--primary" onClick={onRetry}>
        Retry now
      </button>
    </main>
  )
}
