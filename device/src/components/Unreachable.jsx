import { useEffect, useState } from 'react'
import Icon from './Icon.jsx'

export default function Unreachable({ conn, retryAt, url, onRetry }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 500)
    return () => clearInterval(t)
  }, [])
  // once it has failed, stay on the warning while it retries
  const [lost, setLost] = useState(false)
  if (conn === 'closed' && !lost) setLost(true)
  const secs = retryAt ? Math.max(0, Math.ceil((retryAt - now) / 1000)) : null
  return (
    <main className="center-screen">
      <div className="panel panel--unreachable" role="alert">
        <Icon name={lost ? 'state-unreachable' : 'state-loading'} className="panel-icon" />
        <h1 className="state-word">{lost ? 'This screen is not connected' : 'Connecting'}</h1>
        {lost && <p className="panel-line">Shout for someone nearby.</p>}
      </div>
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
