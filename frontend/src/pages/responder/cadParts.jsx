// Small pieces shared by the live feed and the incident history.
import { useState } from 'react';
import { Phone, Copy, Check } from 'lucide-react';
import { clockTime } from './cadText';

export function PhoneNumber({ phone }) {
  const [result, setResult] = useState(null); // { phone, ok }
  if (!phone) return <div className="muted">No phone number on record</div>;
  const copy = async () => {
    let ok = true;
    try { await navigator.clipboard.writeText(phone); } catch { ok = false; }
    setResult({ phone, ok });
  };
  const state = result?.phone === phone ? result : null;
  return (
    <div className="cad-phone">
      <span className="number">{phone}</span>
      <a className="btn btn-outline" href={`tel:${phone.replace(/\s+/g, '')}`} aria-label={`Call ${phone}`}>
        <Phone size={16} aria-hidden="true" /> Call
      </a>
      <button type="button" className="btn btn-outline" onClick={copy} aria-label={`Copy ${phone}`}>
        {state?.ok ? <Check size={16} aria-hidden="true" /> : <Copy size={16} aria-hidden="true" />}
        {state?.ok ? 'Copied' : 'Copy'}
      </button>
      <span role="status">{state && !state.ok ? 'Could not copy. Select the number instead.' : ''}</span>
    </div>
  );
}

// Only times the backend records are shown; it stores none for escalation or closing.
export function Timeline({ incident: a }) {
  const received = a.created_at || a.timestamp;
  const happenedLate = a.stale && a.timestamp && a.timestamp !== received;
  const closed = a.outcome === 'resolved' || a.outcome === 'false_alarm';
  const steps = [];
  if (happenedLate) steps.push({ label: 'Happened (delivered late)', at: a.timestamp });
  steps.push({ label: 'Received', at: received });
  if (a.escalated) steps.push({ label: 'Escalated: not accepted in time' });
  if (a.responded_at) steps.push({ label: `Accepted by ${a.responder_name || 'a unit'}`, at: a.responded_at });
  else if (!closed) steps.push({ label: a.outcome === 'acknowledged' ? `Accepted by ${a.responder_name || 'a unit'}` : 'Not accepted yet' });
  if (a.outcome === 'resolved') steps.push({ label: 'Resolved' });
  else if (a.outcome === 'false_alarm') steps.push({ label: `Closed as false alarm${a.responder_name ? ` by ${a.responder_name}` : ''}` });
  return (
    <ol className="cad-timeline" aria-label="Incident timeline">
      {steps.map((s) => (
        <li key={s.label}>
          {s.at ? <time dateTime={s.at}>{clockTime(s.at)}</time> : <span className="no-time" aria-hidden="true">—</span>}
          <span>{s.label}</span>
        </li>
      ))}
    </ol>
  );
}
