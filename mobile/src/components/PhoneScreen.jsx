import { useState } from 'react'
import HelpThrice from '../../../device/src/components/HelpThrice.jsx'
import { HELP_THRICE } from '../../../device/src/lib/alertText.js'

export default function PhoneScreen({ state, base, voiceOn, onVoice, helpThrice, onHelpThrice, showReadings, onReadings, onBack, onUnlink, onTestVoice }) {
  const [confirming, setConfirming] = useState(false)
  const [refused, setRefused] = useState(false)
  const { link, phone, spool } = state
  return (
    <main className="main link-screen">
      <h1>This phone</h1>
      <h2>Voice and claps</h2>
      <p className="help">
        When on, the phone listens for the word HELP, then 2 claps, then Police, Health or Fire (or silence). A
        10 second countdown starts and you can press STOP. It listens only while this app is open and on screen,
        not when it is closed or the phone is locked. The sound is checked on this phone: it is not sent anywhere
        and not saved. It can mishear, so the buttons always work.
      </p>
      <button
        type="button"
        className="btn"
        aria-pressed={voiceOn}
        onClick={async () => setRefused(!(await onVoice(!voiceOn)))}
      >
        {voiceOn ? 'Turn off voice and claps' : 'Turn on voice and claps'}
      </button>
      {refused && (
        <p className="err-line" role="alert">
          The microphone is not allowed. Allow it for MTEAS Home in the phone&apos;s settings. The buttons still work.
        </p>
      )}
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
      <p className="help">The phone&apos;s location is not used.</p>
      <button type="button" className="btn" onClick={onTestVoice}>
        Test the voice
      </button>
      <button type="button" className="btn btn--primary" onClick={onBack}>
        Back
      </button>
      {/* below Back, so that Back stays on a small screen without scrolling */}
      {voiceOn && (
        <>
          <h2>{HELP_THRICE.title}</h2>
          <HelpThrice on={helpThrice} onChange={onHelpThrice} />
        </>
      )}
      {voiceOn && (
        <button type="button" className="btn" aria-pressed={showReadings} onClick={() => onReadings(!showReadings)}>
          {showReadings ? 'Hide test readings' : 'Show test readings'}
        </button>
      )}
      {voiceOn && showReadings && (
        <p className="help">For testing: the bar at the top shows the words last heard and how loud the claps were. The words
          stay on this phone.</p>
      )}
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
