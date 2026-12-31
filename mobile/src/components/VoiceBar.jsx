import Icon from '../../../device/src/components/Icon.jsx'

// On every screen while voice is turned on. "Listening" only when the microphone really is open.
export default function VoiceBar({ voice, quiet, counting, readings, helpThrice }) {
  const open = !quiet && ['ready', 'claps', 'word', 'failed'].includes(voice.state)
  let word = 'Starting the microphone...'
  if (quiet) word = 'Not listening (quiet)'
  else if (voice.state === 'error') word = 'Not listening'
  else if (open) word = 'Listening'
  let hint = voice.line
  if (counting) hint = 'Press STOP to cancel.'
  else if (voice.state === 'ready') hint = `Say HELP, then clap 2 times.${helpThrice ? ' Or say HELP 3 times.' : ''}`
  else if (voice.state === 'error') hint = `${voice.line} The buttons still work.`
  return (
    <div className={`voice-bar${open ? ' voice-bar--open' : ''}`} role="status">
      <Icon name={open ? 'state-listening' : 'state-not-listening'} />
      <p>
        <strong>{word}</strong>
        {!quiet && <span>{hint}</span>}
        {!quiet && readings?.keyword && (
          <span>
            Heard: {readings.keyword.text || 'no words'}
            {readings.keyword.hit ? ' (HELP)' : ''}. Room {readings.keyword.room}, clap level {readings.keyword.threshold}.
          </span>
        )}
        {!quiet && readings?.claps && (
          <span>
            Last claps: {readings.claps.count}. Loudest {readings.claps.peak}, needed {readings.claps.threshold}.
          </span>
        )}
      </p>
    </div>
  )
}
