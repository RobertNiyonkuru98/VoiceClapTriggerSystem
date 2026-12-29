import { useState } from 'react'

export default function PhoneScreen({ state, base, onBack, onUnlink, onTestVoice }) {
  const [confirming, setConfirming] = useState(false)
  const { link, phone, spool } = state
  return (
    <main className="main link-screen">
      <h1>This phone</h1>
      <p>Home: {link.household || 'not confirmed yet'}</p>
      <p>Server: {base}</p>
      <p>
        Server last heard this phone:{' '}
        {phone.lastHeard ? new Date(phone.lastHeard).toLocaleTimeString() : 'not since the app was opened'}
      </p>
      <p className="help">
        The server is told about once a minute, only while this app is open. After 3 minutes without it, the
        administrator sees this device as silent.
      </p>
      <p className="help">No voice word and no claps in this version. The phone&apos;s location is not used.</p>
      <button type="button" className="btn" onClick={onTestVoice}>
        Test the voice
      </button>
      <button type="button" className="btn btn--primary" onClick={onBack}>
        Back
      </button>
      {confirming ? (
        <div className="alert-confirm" role="group" aria-label="Confirm unlink">
          <p className="alert-question">
            Unlink this phone?{spool > 0 ? ' The unsent alert will be deleted and never sent.' : ''}
          </p>
          <button type="button" className="btn" onClick={onUnlink}>
            Yes, unlink
          </button>
          <button type="button" className="btn" onClick={() => setConfirming(false)}>
            No
          </button>
        </div>
      ) : (
        <button type="button" className="btn btn--text" onClick={() => setConfirming(true)}>
          Unlink this phone
        </button>
      )}
    </main>
  )
}
