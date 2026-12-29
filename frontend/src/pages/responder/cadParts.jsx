// Small pieces shared by the live feed and the incident history.
import { useState } from 'react';
import { Copy, Check } from 'lucide-react';
import Icon from '../../components/Icon';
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
        <Icon name="action-call" /> Call
      </a>
      <button type="button" className="btn btn-outline" onClick={copy} aria-label={`Copy ${phone}`}>
        {state?.ok ? <Check size={20} aria-hidden="true" /> : <Copy size={20} aria-hidden="true" />}
        {state?.ok ? 'Copied' : 'Copy'}
      </button>
      <span role="status">{state && !state.ok ? 'Could not copy. Select the number instead.' : ''}</span>
    </div>
  );
}

// Trusted people and community first responders who answered their link. Not other units.
export function Helpers({ helpers }) {
  const answered = (helpers || []).filter((h) => h.response);
  if (!answered.length) return null;
  return (
    <div role="status">
      <h3 className="col-title">People near the home (not responders)</h3>
      <ul>
        {answered.map((h) => (
          <li key={h.id}>
            <strong>{h.name}</strong> ({h.kind === 'volunteer' ? 'community first responder' : 'trusted person'}):{' '}
            {h.response === 'going' ? 'going' : 'cannot go'}
          </li>
        ))}
      </ul>
    </div>
  );
}

// Information only: it changes nothing about the queue or what a responder must do.
export function FalseAlarmHistory({ count }) {
  if (!count) return null;
  return (
    <p className="muted">
      False alarms from this home in the last 30 days: <strong>{count}</strong>. Respond as usual.
    </p>
  );
}

// Only times the backend records are shown; it stores none for escalation or closing.
export function Timeline({ incident: a }) {
  const received = a.created_at || a.timestamp;
  const happenedLate = a.stale && a.timestamp && a.timestamp !== received;
  const closed = a.outcome === 'resolved' || a.outcome === 'false_alarm';
  const steps = [];
  if (happenedLate) steps.push({ icon: 'place-home', label: 'Happened (delivered late)', at: a.timestamp });
  steps.push({ icon: 'state-received', label: 'Received', at: received });
  if (a.escalated) steps.push({ icon: 'state-no-answer', label: 'Escalated: not accepted in time' });
  if (a.responded_at) steps.push({ icon: 'state-accepted', label: `Accepted by ${a.responder_name || 'a unit'}`, at: a.responded_at });
  else if (!closed) {
    steps.push(a.outcome === 'acknowledged'
      ? { icon: 'state-accepted', label: `Accepted by ${a.responder_name || 'a unit'}` }
      : { icon: 'state-no-answer', label: 'Not accepted yet' });
  }
  if (a.outcome === 'resolved') steps.push({ icon: 'state-closed', label: 'Resolved' });
  else if (a.outcome === 'false_alarm') steps.push({ icon: 'state-false-alarm', label: `Closed as false alarm${a.responder_name ? ` by ${a.responder_name}` : ''}` });
  return (
    <ol className="timeline" aria-label="Incident timeline">
      {steps.map((s) => (
        <li key={s.label}>
          <span className="step-square"><Icon name={s.icon} /></span>
          <span>
            {s.at && <><time dateTime={s.at}>{clockTime(s.at)}</time>{' '}</>}
            {s.label}
          </span>
        </li>
      ))}
    </ol>
  );
}
