import { SERVICES } from '../lib/services.js'
import { msg } from '../lib/protocol.js'
import ServiceSign from './ServiceSign.jsx'

// One touch starts the same cancellable countdown as HELP, for that service.
export default function ServiceTiles({ send }) {
  return (
    <div className="tiles" role="group" aria-label="Call a service">
      {SERVICES.map((s) => (
        <button key={s} type="button" className="tile" onClick={() => send(msg.button(s))}>
          <ServiceSign service={s} />
        </button>
      ))}
    </div>
  )
}
