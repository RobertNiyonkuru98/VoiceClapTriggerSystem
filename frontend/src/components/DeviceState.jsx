import Icon from './Icon'

// What a console may say about a home device: it is on battery, or it has gone silent.
// `device` is {status, power, seconds_since_seen} from the server.
export default function DeviceState({ device }) {
  if (!device) return null
  const silent = device.status === 'offline'
  const power = device.power === 'battery' ? ['power-battery', 'on battery']
    : device.power === 'battery_low' ? ['power-battery-low', 'battery low'] : null
  if (!silent && !power) return null
  const min = Math.max(1, Math.round((device.seconds_since_seen || 0) / 60))
  return (
    <>
      {silent && (
        <span className="conn conn-down">
          <Icon name="state-saved-offline" />
          Home device silent for {min} min
        </span>
      )}
      {power && (
        <span className="conn conn-down">
          <Icon name={power[0]} />
          {/* a silent device can only tell what it said last */}
          {silent ? `Last said: ${power[1]}` : `Home device ${power[1]}`}
        </span>
      )}
    </>
  )
}
