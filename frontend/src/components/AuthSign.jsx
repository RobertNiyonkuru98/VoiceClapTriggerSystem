import ServiceSign from './ServiceSign'
import StateArt from './StateArt'

// The head of every sign-in and sign-up card: the name, help on its way, and the three service signs.
export default function AuthSign() {
  return (
    <div className="auth-sign on-ink">
      <span className="brand">MTEAS</span>
      <StateArt name="state-help-coming" />
      <div className="row">
        <ServiceSign category="police" word />
        <ServiceSign category="health" word />
        <ServiceSign category="fire" word />
      </div>
    </div>
  )
}
