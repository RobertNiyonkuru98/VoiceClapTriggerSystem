import StateTag from './StateTag';

// Text as well as colour: nobody has acknowledged this alert in time.
export default function EscalatedBadge() {
  return <StateTag state="escalated" title="Not acknowledged in time" />;
}
