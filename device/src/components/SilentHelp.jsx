import HoldButton from './HoldButton.jsx'
import Icon from './Icon.jsx'
import { msg } from '../lib/protocol.js'
import { SILENT } from '../lib/alertText.js'

export const SILENT_HOLD_MS = 1500

// A large plate for an elbow (or a foot on a low screen). It has to be held, so a
// knock does nothing; the alert it starts makes no sound and has the same STOP.
export default function SilentHelp({ practice, send }) {
  return (
    <HoldButton
      className="btn btn--silent"
      holdMs={SILENT_HOLD_MS}
      onHold={() => send(msg.button(undefined, { silent: true }))}
    >
      <Icon name="mute" />
      <span>
        {SILENT.label}
        <span className="btn-hint">{practice ? SILENT.practiceHint : SILENT.hint}</span>
      </span>
    </HoldButton>
  )
}
