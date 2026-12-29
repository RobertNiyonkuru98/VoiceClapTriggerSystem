import HoldButton from './HoldButton.jsx'
import Icon from './Icon.jsx'
import { msg } from '../lib/protocol.js'
import { PRACTICE } from '../lib/alertText.js'

// HELP sends at once. In practice mode a press rehearses and holding it is real.
export default function HelpButton({ practice, send, onSent, hint }) {
  const press = (opts) => {
    send(msg.button(undefined, opts))
    onSent?.()
  }
  return (
    <HoldButton
      className="btn btn--help"
      onPress={() => press()}
      onHold={practice ? () => press({ real: true }) : undefined}
    >
      <span className="help-word">
        <Icon name="action-call" />
        HELP
      </span>
      {hint && <span className="btn-hint">{practice ? PRACTICE.helpHint : hint}</span>}
    </HoldButton>
  )
}
