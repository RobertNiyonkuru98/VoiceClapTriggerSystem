import ServiceSign from './ServiceSign'

// The head of every sign-in and sign-up card: the name and the three service signs.
export default function AuthSign() {
  return (
    <div className="auth-sign on-ink">
      <span className="brand">MTEAS</span>
      <div className="row">
        <ServiceSign category="police" word />
        <ServiceSign category="health" word />
        <ServiceSign category="fire" word />
      </div>
    </div>
  )
}
