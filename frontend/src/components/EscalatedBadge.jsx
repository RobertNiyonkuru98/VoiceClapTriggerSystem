// Text as well as colour: nobody has acknowledged this alert in time.
export default function EscalatedBadge() {
  return (
    <span
      title="Not acknowledged in time"
      style={{ fontSize: '0.7rem', fontWeight: 700, padding: '2px 8px', borderRadius: 'var(--radius-pill)', background: 'var(--color-accent-wash)', color: 'var(--color-accent)', border: '1px solid var(--color-accent-line)', whiteSpace: 'nowrap' }}
    >
      ESCALATED
    </span>
  );
}
