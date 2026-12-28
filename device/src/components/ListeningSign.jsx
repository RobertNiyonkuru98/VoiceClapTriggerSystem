import { useEffect } from 'react'
import { msg } from '../lib/protocol.js'
import { LISTENING } from '../lib/alertText.js'

// The unmistakable sign. The engine sends audio only while this keeps confirming
// that it is on screen (hidden or closed window = no confirmation = no audio).
export default function ListeningSign({ session, send }) {
  useEffect(() => {
    const confirm = () => {
      if (document.visibilityState === 'visible') send(msg.listeningShown(session))
    }
    confirm()
    const timer = setInterval(confirm, 1000)
    return () => clearInterval(timer)
  }, [session, send])

  return (
    <div className="listening" role="alert">
      <p className="listening-line">{LISTENING.sign}</p>
      <button type="button" className="btn listening-stop" onClick={() => send(msg.stopListening())}>
        {LISTENING.stop}
      </button>
    </div>
  )
}
