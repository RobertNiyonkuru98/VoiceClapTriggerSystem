import ServiceSign from '../../components/ServiceSign';

const ROLE_LABELS = {
  health_responder: 'Health Services',
  fire_responder:   'Fire Department',
  police_responder: 'Police / Security',
};

export default function ResponderProfile({ user }) {
  return (
    <div className="page">
      <h1>Profile</h1>
      <div className="card profile">
        <ServiceSign category={user.role.split('_')[0]} className="sign-large" />
        <div>
          <div className="muted">Account</div>
          <h2>{user.username}</h2>
        </div>
        <div>
          <div className="muted">Service</div>
          <strong>{ROLE_LABELS[user.role] || user.role}</strong>
        </div>
        <p>To change your password, contact your system administrator.</p>
      </div>
    </div>
  );
}
