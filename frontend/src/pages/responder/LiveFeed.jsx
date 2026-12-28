import { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { CheckCircle, BellRing, Navigation, FileText } from 'lucide-react';
import BaseMap from '../../components/BaseMap';
import EscalatedBadge from '../../components/EscalatedBadge';
import { isButton, triggerText } from '../../components/alertText';

// --- Sound Alarm Helper ----------------------------------------------------
const beepBase64 = "data:audio/wav;base64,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"

const MUTE_KEY = 'cad_alarm_muted';
const readMuted = () => { try { return localStorage.getItem(MUTE_KEY) === '1'; } catch { return false; } };
const writeMuted = (v) => { try { localStorage.setItem(MUTE_KEY, v ? '1' : '0'); } catch { /* storage unavailable */ } };

let alarmAudio = null;
function playAlarm() {
  if (!alarmAudio) {
    alarmAudio = new Audio(beepBase64);
    alarmAudio.loop = true;
    alarmAudio.volume = 0.6;
  }
  alarmAudio.play().catch(e => console.log('Audio blocked by browser:', e));
}
function stopAlarm() {
  if (alarmAudio) alarmAudio.pause();
}

// --- Per-role SOP checklist --------------------------------------------------
// Real dispatch workflows differ by service; this replaces one identical
// checklist shared by fire/health/police with role-appropriate steps.
const SOP_STEPS = {
  fire_responder: [
    { key: 'enRoute',   label: 'Unit En Route' },
    { key: 'arrived',   label: 'Arrived on Scene' },
    { key: 'contained', label: 'Fire Contained / Scene Safe' },
  ],
  health_responder: [
    { key: 'enRoute',  label: 'Unit En Route' },
    { key: 'arrived',  label: 'Arrived on Scene' },
    { key: 'assessed', label: 'Patient Assessed' },
  ],
  police_responder: [
    { key: 'enRoute', label: 'Unit En Route' },
    { key: 'arrived', label: 'Arrived on Scene' },
    { key: 'secured', label: 'Scene Secured' },
  ],
};
const DEFAULT_SOP_STEPS = [
  { key: 'enRoute', label: 'Unit En Route' },
  { key: 'arrived', label: 'Arrived on Scene' },
];

// Police responders serve both "police" and "danger" (button presses use "danger").
function isForRole(category, role) {
  const prefix = role.split('_')[0];
  return category === prefix || (prefix === 'police' && category === 'danger');
}

// --- Wait-time aging badge ---------------------------------------------------
function waitBadge(createdAt, now) {
  const elapsed = Math.max(0, Math.floor((now - new Date(createdAt).getTime()) / 1000));
  const mins = Math.floor(elapsed / 60);
  const secs = elapsed % 60;
  const label = mins > 0 ? `${mins}m ${secs}s` : `${secs}s`;
  const color = elapsed >= 180 ? 'var(--color-accent)' : elapsed >= 60 ? 'var(--color-amber)' : 'var(--color-action)';
  return { label, color };
}

// --- Delayed-alert detection -------------------------------------------------
// Mirrors the server's WS `stale` flag (>5 min between the event and its arrival)
// so REST-loaded incidents behave the same after a reload.
const STALE_MS = 5 * 60 * 1000;
function markStale(a, prev) {
  const orig = new Date(a.timestamp || a.created_at).getTime();
  const derived = a.outcome === 'activated' && Number.isFinite(orig) && Date.now() - orig > STALE_MS;
  return { ...a, stale: a.stale === true || prev?.stale === true || derived };
}

function DelayedBadge({ alert }) {
  if (!alert.stale) return null;
  const when = new Date(alert.timestamp || alert.created_at);
  return (
    <span title="This alert reached the system late" style={{ fontSize: '0.7rem', fontWeight: 700, padding: '2px 8px', borderRadius: 999, background: 'rgba(138,106,31,0.1)', color: 'var(--color-amber)', border: '1px solid rgba(138,106,31,0.35)', whiteSpace: 'nowrap' }}>
      DELAYED ALERT - occurred {when.toLocaleString()}
    </span>
  );
}

const RECONNECT_MIN_MS = 1000;
const RECONNECT_MAX_MS = 30000;

function directionsUrl(location) {
  if (!location || typeof location.lat !== 'number' || typeof location.lng !== 'number') return null;
  return `https://www.google.com/maps/dir/?api=1&destination=${location.lat},${location.lng}`;
}

function Fact({ label, value, mono }) {
  return (
    <div>
      <div className="eyebrow">{label}</div>
      <div className={mono ? 'mono' : undefined} style={{ fontSize: mono ? 11 : 12, color: 'var(--color-ink)' }}>
        {value || '—'}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------

export default function LiveFeed({ user, setUser }) {
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [alarmActive, setAlarmActive] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [notesDraft, setNotesDraft] = useState({});
  const [conflictMsg, setConflictMsg] = useState('');
  const [confirmFalseId, setConfirmFalseId] = useState(null);
  const [connState, setConnState] = useState('ok'); // 'ok' | 'lost' | 'expired'
  const [selectedId, setSelectedId] = useState(null);
  const [lastUpdate, setLastUpdate] = useState(() => Date.now());
  const flashInterval = useRef(null);
  const mutedRef = useRef(readMuted());
  const [muted, setMuted] = useState(mutedRef.current);
  const alertsRef = useRef([]);
  alertsRef.current = alerts;
  const sopSteps = SOP_STEPS[user.role] || DEFAULT_SOP_STEPS;

  // Returns the promise so callers can chain; alarmOnNew re-alarms for incidents
  // we had not seen before (e.g. missed while the socket was down).
  const refetchAlerts = (alarmOnNew = false) => {
    return axios.get(`/api/events?outcome=activated,acknowledged`)
      .then(res => {
        const prevById = new Map(alertsRef.current.map(a => [a.id, a]));
        const myAlerts = res.data
          .filter(a => isForRole(a.category, user.role))
          .map(a => markStale(a, prevById.get(a.id)));
        setAlerts(myAlerts);
        const fresh = myAlerts.filter(a => !prevById.has(a.id) && a.outcome !== 'acknowledged');
        if (alarmOnNew && fresh.length > 0) triggerAlarm(fresh[0]);
      })
      .catch(console.error);
  };

  // --- Live wait-time ticker -------------------------------------------------
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);

  // --- WebSocket Connection ------------------------------------------------
  useEffect(() => {
    // Request desktop notification permission on load
    if (Notification.permission === 'default') {
      Notification.requestPermission();
    }

    const wsBase = import.meta.env.VITE_WS_URL || 'ws://localhost:8000';
    let ws = null;
    let closedByUs = false;
    let attempt = 0;
    let retryTimer = null;

    const connect = () => {
      ws = new WebSocket(`${wsBase}/ws/responder`);
      const mine = ws;

      // The server authenticates the socket with a first-message JWT handshake and
      // derives our role itself; it closes with 4401 if the token is bad/expired.
      // The handshake must be re-sent on every reconnect.
      mine.onopen = () => {
        mine.send(JSON.stringify({ type: 'auth', token: localStorage.getItem('token') }));
        console.log("Responder CAD Connected");
      };
      mine.onclose = (ev) => {
        if (closedByUs || mine !== ws) return;
        if (ev.code === 4401) {
          console.warn('Live feed rejected: session expired or invalid. Please log in again.');
          setConnState('expired');
          localStorage.removeItem('token');
          delete axios.defaults.headers.common['Authorization'];
          retryTimer = setTimeout(() => setUser && setUser(null), 2500);
          return;
        }
        setConnState('lost');
        const delay = Math.min(RECONNECT_MAX_MS, RECONNECT_MIN_MS * 2 ** attempt);
        attempt += 1;
        retryTimer = setTimeout(connect, delay);
      };
      // onerror is always followed by onclose, which drives the reconnect.
      mine.onerror = () => {};
      mine.onmessage = (event) => {
        const data = JSON.parse(event.data);
        setLastUpdate(Date.now());
        if (data.type === 'auth_ok') {
          const wasDown = attempt > 0;
          attempt = 0;
          setConnState('ok');
          // Catch up on anything raised while we were offline.
          if (wasDown) refetchAlerts(true);
        } else if (data.type === 'emergency_alert') {
          // Only accept if matches my role category
          if (isForRole(data.category, user.role)) {
            const newAlert = { ...data, stale: data.stale === true };
            setAlerts(prev => prev.some(a => a.id === newAlert.id) ? prev : [newAlert, ...prev]);
            triggerAlarm(newAlert);
          }
        } else if (data.type === 'status_update') {
          // Multi-unit awareness: another responder (possibly on a different
          // browser) acknowledged/resolved an incident -- reflect it live so
          // this console never shows a stale "still incoming" alert.
          if (data.outcome === 'resolved' || data.outcome === 'false_alarm') {
            const gone = alertsRef.current.find(a => a.id === data.id);
            setAlerts(prev => prev.filter(a => a.id !== data.id));
            if (gone && data.outcome === 'false_alarm') {
              setConflictMsg(`Incident #${data.id} was marked a false alarm${data.source === 'resident' ? ' by the resident' : ''}.`);
              // Don't keep ringing for an incident that no longer exists.
              if (!alertsRef.current.some(a => a.id !== data.id && a.outcome !== 'acknowledged')) silenceAlarm();
            }
          } else {
            setAlerts(prev => prev.map(a => a.id === data.id
              ? { ...a, outcome: data.outcome, responder_name: data.responder_name, responded_at: data.responded_at }
              : a));
          }
        } else if (data.type === 'escalation') {
          setAlerts(prev => prev.map(a => a.id === data.id ? { ...a, escalated: true } : a));
        }
      };
    };
    connect();

    // Fetch initial active alerts
    axios.get(`/api/events?outcome=activated,acknowledged`)
      .then(res => {
        // Only accept if matches my role category
        const myAlerts = res.data
          .filter(a => isForRole(a.category, user.role))
          .map(a => markStale(a));
        setAlerts(myAlerts);
        setLastUpdate(Date.now());
        // If there are unacknowledged alerts, trigger alarm
        if (myAlerts.some(a => a.outcome !== 'acknowledged')) {
          triggerAlarm(myAlerts[0]);
        }
      })
      .finally(() => setLoading(false));

    return () => { closedByUs = true; clearTimeout(retryTimer); if (ws) ws.close(); stopAlarm(); clearInterval(flashInterval.current); };
  }, [user]);

  // --- Alarm Logic ---------------------------------------------------------
  const triggerAlarm = (alert) => {
    if (alarmActive) return;
    setAlarmActive(true);
    if (!mutedRef.current) playAlarm();

    if (Notification.permission === 'granted') {
      new Notification(`NEW ${alert.category.toUpperCase()} EMERGENCY!`, {
        body: `${isButton(alert) ? 'Button pressed. ' : ''}Location: ${alert.location?.address || 'Unknown'}`,
      });
    }

    if (!flashInterval.current) {
      let toggle = false;
      flashInterval.current = setInterval(() => {
        document.title = toggle ? 'EMERGENCY DISPATCH!' : 'MTEAS Responder';
        toggle = !toggle;
      }, 800);
    }
  };

  const setMute = (v) => { mutedRef.current = v; setMuted(v); writeMuted(v); };

  const silenceAlarm = () => {
    setAlarmActive(false);
    stopAlarm();
    clearInterval(flashInterval.current);
    flashInterval.current = null;
    document.title = 'MTEAS Responder CAD';
  };

  // --- Actions -------------------------------------------------------------
  const handleAcknowledge = async (id) => {
    setConflictMsg('');
    try {
      await axios.patch(`/api/events/${id}/status`, {
        status: 'acknowledged',
        responder_name: user.username
      });
      setAlerts(prev => prev.map(a => a.id === id ? { ...a, outcome: 'acknowledged', responder_name: user.username } : a));

      // Stop alarm if no more unacknowledged alerts
      const stillUnacked = alerts.filter(a => a.id !== id && a.outcome !== 'acknowledged');
      if (stillUnacked.length === 0) silenceAlarm();
    } catch (e) {
      if (e.response?.status === 409) {
        setConflictMsg(e.response.data?.detail || 'Another unit already took this incident.');
        refetchAlerts();
      } else {
        console.error(e);
      }
    }
  };

  const handleToggleSop = (id, field) => {
    setAlerts(prev => prev.map(a => {
      if (a.id === id) {
        return { ...a, sop: { ...(a.sop || {}), [field]: !a.sop?.[field] } };
      }
      return a;
    }));
  };

  const handleResolve = async (id) => {
    try {
      await axios.patch(`/api/events/${id}/status`, { status: 'resolved', notes: notesDraft[id] || '' });
      setAlerts(prev => prev.filter(a => a.id !== id));
      setNotesDraft(prev => { const next = { ...prev }; delete next[id]; return next; });
    } catch (e) {
      if (e.response?.status === 409) {
        setConflictMsg(e.response.data?.detail || 'This incident has changed.');
        refetchAlerts();
      } else {
        console.error(e);
      }
    }
  };

  const handleFalseAlarm = async (id) => {
    setConflictMsg('');
    setConfirmFalseId(null);
    try {
      await axios.patch(`/api/events/${id}/status`, { status: 'false_alarm', notes: notesDraft[id] || '' });
      setAlerts(prev => prev.filter(a => a.id !== id));
      if (!alertsRef.current.some(a => a.id !== id && a.outcome !== 'acknowledged')) silenceAlarm();
    } catch (e) {
      if (e.response?.status === 409 || e.response?.status === 403) {
        setConflictMsg(e.response.data?.detail || 'This incident has changed.');
        refetchAlerts();
      } else {
        setConflictMsg('Could not mark the false alarm. Please try again.');
        console.error(e);
      }
    }
  };

  // --- Layout --------------------------------------------------------------
  // Queue priority: unacknowledged first, oldest first (the longer an alert has
  // waited, the higher its priority). Acknowledged follow.
  const unacknowledged = alerts
    .filter(a => a.outcome !== 'acknowledged')
    .sort((a, b) => new Date(a.created_at) - new Date(b.created_at));
  const active = alerts.filter(a => a.outcome === 'acknowledged');
  const queue = [...unacknowledged, ...active];

  const selected =
    alerts.find(a => a.id === selectedId) || unacknowledged[0] || active[0] || null;
  const selectedIsUnacked = selected && selected.outcome !== 'acknowledged';
  const selectedAllDone = selected ? sopSteps.every(s => selected.sop?.[s.key]) : false;
  const selectedDir = selected ? directionsUrl(selected.location) : null;
  const freshCount = unacknowledged.length;

  const connChip =
    connState === 'expired'
      ? { cls: 'chip chip-off', label: 'Session expired' }
      : connState === 'lost'
        ? { cls: 'chip chip-warn', label: 'Reconnecting' }
        : { cls: 'chip chip-live', label: 'Live' };

  return (
    <div className="animate-slide-in" style={{ height: 'calc(100vh - 120px)', display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>

      {/* Header: eyebrow, title, facts strip, connection chip */}
      <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', gap: 'var(--space-4)', flexShrink: 0 }}>
        <div>
          <div className="eyebrow">Dispatch · {user.role.replace('_', ' ')}</div>
          <h1 style={{ margin: 0 }}>CAD Terminal</h1>
          <div style={{ display: 'flex', gap: 'var(--space-5)', marginTop: 'var(--space-2)', fontSize: 11, color: 'var(--color-muted)' }}>
            <span>{freshCount} incoming</span>
            <span>{active.length} active</span>
            <span className="mono">updated {new Date(lastUpdate).toLocaleTimeString()}</span>
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)' }}>
          <span className={connChip.cls} role="status">
            <span className="dot" style={{ background: 'currentColor' }} />
            {connChip.label}
          </span>
          {alarmActive && (
            <button className="btn btn-primary" onClick={() => { setMute(true); silenceAlarm(); }}>
              <BellRing size={16} /> Silence alarm
            </button>
          )}
          {!alarmActive && muted && (
            <button className="btn btn-outline" onClick={() => setMute(false)}>
              <BellRing size={16} /> Alarm muted — unmute
            </button>
          )}
        </div>
      </div>

      {/* Alarm banner: full-width on any new unacked alert */}
      {alarmActive && (() => {
        const target = unacknowledged[0] || active[0] || null;
        return (
          <div
            role="alert"
            style={{
              display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 'var(--space-4)',
              padding: 'var(--space-3) var(--space-5)', flexShrink: 0,
              borderRadius: 'var(--radius-tile)', border: '1px solid rgba(180,85,45,0.45)',
              borderLeft: '4px solid var(--color-accent)', background: 'rgba(180,85,45,0.08)',
            }}
          >
            <div style={{ fontWeight: 600 }}>
              <span style={{ color: 'var(--color-accent)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                {target?.category || 'general'}
              </span>
              {' — '}
              {target?.location?.address || 'Unknown location'}
            </div>
            {target && (
              <button className="btn btn-primary" onClick={() => setSelectedId(target.id)}>
                View
              </button>
            )}
          </div>
        );
      })()}

      {conflictMsg && (
        <div role="alert" style={{ flexShrink: 0, padding: 'var(--space-3) var(--space-4)', borderRadius: 'var(--radius-control)', background: 'rgba(138,106,31,0.08)', border: '1px solid rgba(138,106,31,0.35)', color: 'var(--color-amber)', fontSize: 12, fontWeight: 600 }}>
          {conflictMsg}
        </div>
      )}

      {/* Workbench: queue 320 · active incident fluid · SOP 260 */}
      <div className="wb-grid">

        {/* Queue */}
        <section className="panel">
          <div className="panel-head">
            <span className="eyebrow">Queue ({queue.length})</span>
          </div>
          <div className="panel-body">
            {loading ? (
              <div style={{ padding: 'var(--space-5)', color: 'var(--color-muted)', fontSize: 12 }}>Loading…</div>
            ) : queue.length === 0 ? (
              <div style={{ padding: 'var(--space-5)', color: 'var(--color-muted)', fontSize: 12 }}>
                No active incidents. Listening…
              </div>
            ) : (
              queue.map((a, idx) => {
                const badge = waitBadge(a.created_at, now);
                const isUnacked = a.outcome !== 'acknowledged';
                const isSel = selected && selected.id === a.id;
                const isOldestUnacked = isUnacked && idx === 0;
                return (
                  <button
                    key={a.id}
                    type="button"
                    onClick={() => setSelectedId(a.id)}
                    className={`qrow${isSel ? ' is-selected' : ''}${isOldestUnacked ? ' is-unacked' : ''}`}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', marginBottom: 4 }}>
                      <span className="dot" style={{ background: `var(--${a.category === 'fire' ? 'fire' : a.category === 'health' ? 'health' : 'police'}-color)` }} />
                      <span style={{ fontWeight: 600, textTransform: 'uppercase', fontSize: 11, letterSpacing: '0.05em' }}>
                        {a.category || 'general'}
                      </span>
                      <span className="mono" style={{ marginLeft: 'auto', color: isUnacked ? badge.color : 'var(--color-muted)' }}>
                        {isUnacked ? 'waiting ' : ''}{badge.label}
                      </span>
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--color-ink)' }}>
                      {a.location?.address || 'Unknown location'}
                    </div>
                    <div style={{ fontSize: 10, color: 'var(--color-muted)' }}>
                      #{a.id} · {isUnacked ? 'Unacknowledged' : `Acknowledged by ${a.responder_name || 'unit'}`}
                      {isButton(a) ? ' · Button pressed' : ''}
                    </div>
                    {isUnacked && a.escalated && <div style={{ marginTop: 4 }}><EscalatedBadge /></div>}
                  </button>
                );
              })
            )}
          </div>
        </section>

        {/* Active incident */}
        <section className="panel">
          <div className="panel-head">
            <span className="eyebrow">Active incident</span>
            {selected && <span className="mono" style={{ color: 'var(--color-muted)' }}>#{selected.id}</span>}
          </div>
          <div className="panel-body">
            {!selected ? (
              <div style={{ padding: 'var(--space-6)', color: 'var(--color-muted)', fontSize: 12 }}>
                No incident selected. Incoming alerts appear here.
              </div>
            ) : (
              <div style={{ padding: 'var(--space-6)', display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                <div>
                  <h1 style={{ margin: 0, textTransform: 'capitalize' }}>{selected.category || 'general'}</h1>
                  <div style={{ color: 'var(--color-muted)', fontSize: 12 }}>
                    {selected.location?.address || 'Unknown location'}
                  </div>
                  {selected.stale && <div style={{ marginTop: 6 }}><DelayedBadge alert={selected} /></div>}
                  {selectedIsUnacked && selected.escalated && <div style={{ marginTop: 6 }}><EscalatedBadge /></div>}
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: 'var(--space-3)', borderTop: '1px solid var(--color-rule)', paddingTop: 'var(--space-4)' }}>
                  <Fact label="Resident" value={selected.location?.owner_name} />
                  <Fact label="Phone" value={selected.location?.phone} mono />
                  <Fact label="Reported" value={selected.modifier_phrase ? `“${selected.modifier_phrase}”` : '—'} />
                  <Fact label="Trigger" value={triggerText(selected)} mono />
                </div>

                {selected.dispatch_text && (
                  <div style={{ fontSize: 12, color: 'var(--color-muted)', background: 'var(--color-canvas)', border: '1px solid var(--color-rule)', borderRadius: 'var(--radius-control)', padding: 'var(--space-3) var(--space-4)' }}>
                    {selected.dispatch_text}
                  </div>
                )}

                <div style={{ display: 'flex', gap: 'var(--space-3)', alignItems: 'center', flexWrap: 'wrap' }}>
                  {selectedIsUnacked ? (
                    <button className="btn btn-primary" onClick={() => handleAcknowledge(selected.id)}>
                      Acknowledge
                    </button>
                  ) : (
                    <span className="chip chip-live">Acknowledged by {selected.responder_name || 'unit'}</span>
                  )}
                  {selectedDir && (
                    <a className="btn btn-outline" href={selectedDir} target="_blank" rel="noopener noreferrer">
                      <Navigation size={14} /> Directions
                    </a>
                  )}
                  {(selectedIsUnacked || selected.responder_name === user.username) && (
                    confirmFalseId === selected.id ? (
                      <span role="group" aria-label="Confirm false alarm" style={{ display: 'flex', gap: 'var(--space-3)', alignItems: 'center', flexWrap: 'wrap' }}>
                        <span style={{ fontSize: 12, fontWeight: 600 }}>Close #{selected.id} as a false alarm?</span>
                        <button type="button" className="btn btn-outline" onClick={() => handleFalseAlarm(selected.id)}>
                          Yes, false alarm
                        </button>
                        <button type="button" className="btn btn-outline" autoFocus onClick={() => setConfirmFalseId(null)}>
                          Keep incident
                        </button>
                      </span>
                    ) : (
                      <button type="button" className="btn btn-outline" onClick={() => setConfirmFalseId(selected.id)}>
                        Mark false alarm
                      </button>
                    )
                  )}
                </div>

                <div style={{ border: '1px solid var(--color-rule)', borderRadius: 'var(--radius-tile)', overflow: 'hidden', height: 236 }}>
                  <BaseMap
                    markers={alerts.filter(a => a.location).map(a => ({
                      id: a.id,
                      lat: a.location.lat,
                      lng: a.location.lng,
                      type: a.category,
                      label: `Dispatch #${a.id}`,
                      sublabel: a.location.address,
                      meta: { Phone: a.location.phone, Time: new Date(a.created_at).toLocaleTimeString() }
                    }))}
                    triangulate={true}
                  />
                </div>
              </div>
            )}
          </div>
        </section>

        {/* SOP checklist */}
        <section className="panel">
          <div className="panel-head">
            <span className="eyebrow">SOP checklist</span>
          </div>
          <div className="panel-body">
            {!selected ? (
              <div style={{ padding: 'var(--space-5)', color: 'var(--color-muted)', fontSize: 12 }}>
                Select an incident to see the SOP.
              </div>
            ) : selectedIsUnacked ? (
              <div style={{ padding: 'var(--space-5)', color: 'var(--color-muted)', fontSize: 12 }}>
                Acknowledge the incident to begin the standard operating procedure.
              </div>
            ) : (
              <div style={{ padding: 'var(--space-5)', display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
                <div>
                  {sopSteps.map((step, i) => {
                    const prevDone = i === 0 || selected.sop?.[sopSteps[i - 1].key];
                    return (
                      <label key={step.key} style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)', padding: 'var(--space-2) 0', cursor: 'pointer', fontSize: 12 }}>
                        <input
                          type="checkbox"
                          checked={selected.sop?.[step.key] || false}
                          onChange={() => handleToggleSop(selected.id, step.key)}
                          disabled={!prevDone}
                        /> {step.label}
                      </label>
                    );
                  })}
                </div>

                <div>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 11, color: 'var(--color-muted)', marginBottom: 4 }}>
                    <FileText size={12} /> Resolution notes
                  </label>
                  <textarea
                    className="input-field"
                    rows={3}
                    placeholder="What happened / outcome for the record…"
                    value={notesDraft[selected.id] || ''}
                    onChange={e => setNotesDraft(prev => ({ ...prev, [selected.id]: e.target.value }))}
                    style={{ resize: 'vertical', fontFamily: 'inherit' }}
                  />
                </div>

                <button
                  className="btn btn-primary"
                  disabled={!selectedAllDone}
                  onClick={() => handleResolve(selected.id)}
                  style={{ width: '100%' }}
                >
                  <CheckCircle size={16} /> Mark resolved
                </button>
                {!selectedAllDone && (
                  <div style={{ fontSize: 10, color: 'var(--color-muted)' }}>Complete all SOP steps to resolve.</div>
                )}
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
