const ROLE_LABELS = {
  health_responder: 'Medical Services',
  fire_responder:   'Fire Department',
  police_responder: 'Police / Security',
};

export default function ResponderProfile({ user }) {
  return (
    <div>
      <h1 style={{ marginBottom: 'var(--space-5)' }}>Profile</h1>
      <div className="card" style={{ maxWidth: 480, display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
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
