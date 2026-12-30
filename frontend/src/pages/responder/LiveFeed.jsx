import { useState, useEffect, useRef, useMemo } from 'react';
import axios from 'axios';
import { BellRing, BellOff } from 'lucide-react';
import Icon from '../../components/Icon';
import ServiceSign from '../../components/ServiceSign';
import StateTag from '../../components/StateTag';
import DeviceState from '../../components/DeviceState';
import StateNote from '../../components/StateNote';
import BaseMap from '../../components/BaseMap';
import { isButton, isDoor, doorNote, DOOR_TEXT, triggerText } from '../../components/alertText';
import { PhoneNumber, Timeline, Helpers, FalseAlarmHistory } from './cadParts';
import ListenPanel from './ListenPanel';
import { whatText, duration, clockTime, categoryName, isForRole, viewFor, answerLines } from './cadText';

// --- Sound Alarm Helper ----------------------------------------------------
const beepBase64 = "data:audio/wav;base64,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"

const MUTE_KEY = 'cad_alarm_muted';
const readMuted = () => { try { return localStorage.getItem(MUTE_KEY) === '1'; } catch { return false; } };
const writeMuted = (v) => { try { localStorage.setItem(MUTE_KEY, v ? '1' : '0'); } catch { /* storage unavailable */ } };
const KEYS_KEY = 'cad_shortcuts_off';
const readKeysOff = () => { try { return localStorage.getItem(KEYS_KEY) === '1'; } catch { return false; } };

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
    { key: 'enRoute',   label: 'Unit en route' },
    { key: 'arrived',   label: 'Arrived on scene' },
    { key: 'contained', label: 'Fire contained, scene safe' },
  ],
  health_responder: [
    { key: 'enRoute',  label: 'Unit en route' },
    { key: 'arrived',  label: 'Arrived on scene' },
    { key: 'assessed', label: 'Patient assessed' },
  ],
  police_responder: [
    { key: 'enRoute', label: 'Unit en route' },
    { key: 'arrived', label: 'Arrived on scene' },
    { key: 'secured', label: 'Scene secured' },
  ],
};
const DEFAULT_SOP_STEPS = [
  { key: 'enRoute', label: 'Unit en route' },
  { key: 'arrived', label: 'Arrived on scene' },
];

// --- Delayed-alert detection -------------------------------------------------
// Mirrors the server's WS `stale` flag (>5 min between the event and its arrival)
// so REST-loaded incidents behave the same after a reload.
const STALE_MS = 5 * 60 * 1000;
function markStale(a, prev) {
  const orig = new Date(a.timestamp || a.created_at).getTime();
  const derived = a.outcome === 'activated' && Number.isFinite(orig) && Date.now() - orig > STALE_MS;
  // Checklist ticks and the escalation mark live on this screen only: keep them across refetches.
  return { ...a, sop: prev?.sop, escalated: a.escalated === true || prev?.escalated === true, stale: a.stale === true || prev?.stale === true || derived };
}

// Text as well as colour for every state.
function StateTags({ alert, me }) {
  const waiting = alert.outcome !== 'acknowledged';
  return (
    <>
      {waiting && alert.escalated && <StateTag state="escalated" />}
      {waiting && !alert.escalated && <StateTag state="waiting" />}
      {!waiting && alert.responder_name === me && <StateTag state="yours" />}
      {!waiting && alert.responder_name !== me && <StateTag state="other">{alert.responder_name || 'a unit'}</StateTag>}
      {alert.stale && <StateTag state="delayed" />}
    </>
  );
}

const RECONNECT_MIN_MS = 1000;
const RECONNECT_MAX_MS = 30000;

function directionsUrl(location) {
  if (!location || typeof location.lat !== 'number' || typeof location.lng !== 'number') return null;
  return `https://www.google.com/maps/dir/?api=1&destination=${location.lat},${location.lng}`;
}

// ---------------------------------------------------------------------------

export default function LiveFeed({ user, setUser }) {
  const [stored, setAlerts] = useState([]); // as the server sends them
  // What this console shows: an added service sees its own acceptance state.
  const alerts = useMemo(() => stored.map(a => viewFor(a, user.role)), [stored, user.role]);
  const [loading, setLoading] = useState(true);
  const [alarmActive, setAlarmActive] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [notesDraft, setNotesDraft] = useState({});
  const [conflictMsg, setConflictMsg] = useState('');
  const [confirmFalseId, setConfirmFalseId] = useState(null);
  const [connState, setConnState] = useState('ok'); // 'ok' | 'lost' | 'expired'
  const [selectedId, setSelectedId] = useState(null);
  const [loadError, setLoadError] = useState(false);
  const [acceptingId, setAcceptingId] = useState(null);
  const [confirmResolveId, setConfirmResolveId] = useState(null);
  const [keysOff, setKeysOff] = useState(readKeysOff);
  const acceptRef = useRef(null);
  const rowRefs = useRef(new Map());
  const [focusAccept, setFocusAccept] = useState(0);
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
          .filter(a => isForRole(a, user.role))
          .map(a => markStale(a, prevById.get(a.id)));
        setAlerts(myAlerts);
        setLoadError(false);
        setLastUpdate(Date.now());
        const fresh = myAlerts.map(a => viewFor(a, user.role))
          .filter(a => !prevById.has(a.id) && a.outcome !== 'acknowledged');
        if (alarmOnNew && fresh.length > 0) triggerAlarm(fresh[0]);
      })
      .catch(e => { console.error(e); setLoadError(true); });
  };

  // --- Live wait-time ticker -------------------------------------------------
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);

  // A home can lose power or go silent after its alert: read that again now and then.
  useEffect(() => {
    const t = setInterval(() => {
      axios.get(`/api/events?outcome=activated,acknowledged`)
        .then(res => {
          const fresh = new Map(res.data.map(e => [e.id, e.device]));
          setAlerts(prev => prev.map(a => fresh.has(a.id) ? { ...a, device: fresh.get(a.id) } : a));
        })
        .catch(() => {});      // the connection chip already says so
    }, 30000);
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
          if (isForRole(data, user.role)) {
            const newAlert = { ...data, stale: data.stale === true };
            setAlerts(prev => prev.some(a => a.id === newAlert.id) ? prev : [newAlert, ...prev]);
            triggerAlarm(viewFor(newAlert, user.role));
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
        } else if (data.type === 'answers') {
          // The resident answered, or an added service accepted.
          const { type: _type, id, ...fields } = data;
          setAlerts(prev => prev.map(a => a.id === id ? { ...a, ...fields } : a));
        } else if (data.type === 'helpers') {
          // A trusted person or community first responder said "I'm going" or "I can't".
          setAlerts(prev => prev.map(a => a.id === data.id ? { ...a, helpers: data.helpers } : a));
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
          .filter(a => isForRole(a, user.role))
          .map(a => markStale(a));
        setAlerts(myAlerts);
        setLastUpdate(Date.now());
        // If there are unacknowledged alerts, trigger alarm
        const waiting = myAlerts.map(a => viewFor(a, user.role)).find(a => a.outcome !== 'acknowledged');
        if (waiting) {
          triggerAlarm(waiting);
        }
      })
      .catch(e => { console.error(e); setLoadError(true); })
      .finally(() => setLoading(false));

    return () => { closedByUs = true; clearTimeout(retryTimer); if (ws) ws.close(); stopAlarm(); clearInterval(flashInterval.current); };
  }, [user]);

  // --- Alarm Logic ---------------------------------------------------------
  const triggerAlarm = (alert) => {
    if (alarmActive) return;
    setAlarmActive(true);
    if (!mutedRef.current) playAlarm();

    if (Notification.permission === 'granted') {
      new Notification(`NEW ${categoryName(alert.added ? { category: alert.also_category } : alert).toUpperCase()} EMERGENCY!`, {
        body: `${isButton(alert) ? 'Button pressed. ' : ''}${isDoor(alert) ? `${DOOR_TEXT}. ` : ''}Location: ${alert.location?.address || 'Unknown'}`,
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

  // Stop ringing once nothing is waiting, however that happened: accepted or
  // closed here, by another unit, by the resident, or found on reconnect.
  useEffect(() => {
    if (alarmActive && !alerts.some(x => x.outcome !== 'acknowledged')) silenceAlarm();
  }, [alerts, alarmActive]); // eslint-disable-line react-hooks/exhaustive-deps

  // --- Actions -------------------------------------------------------------
  const handleAcknowledge = async (id) => {
    setConflictMsg('');
    setAcceptingId(id);
    try {
      await axios.patch(`/api/events/${id}/status`, {
        status: 'acknowledged',
        responder_name: user.username
      });
      setAlerts(prev => prev.map(a => {
        if (a.id !== id) return a;
        return viewFor(a, user.role).added
          ? { ...a, also_responder_name: user.username }
          : { ...a, outcome: 'acknowledged', responder_name: user.username };
      }));
      setSelectedId(id);

      // Stop alarm if no more unacknowledged alerts
      const stillUnacked = alerts.filter(a => a.id !== id && a.outcome !== 'acknowledged');
      if (stillUnacked.length === 0) silenceAlarm();
    } catch (e) {
      if (e.response?.status === 409) {
        setConflictMsg(e.response.data?.detail || 'Another unit already took this incident.');
        refetchAlerts();
      } else {
        setConflictMsg(`Could not accept incident #${id}. It is still waiting. Please try again.`);
        console.error(e);
      }
    } finally {
      setAcceptingId(null);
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
    setConflictMsg('');
    setConfirmResolveId(null);
    try {
      await axios.patch(`/api/events/${id}/status`, { status: 'resolved', notes: notesDraft[id] || '' });
      setAlerts(prev => prev.filter(a => a.id !== id));
      setNotesDraft(prev => { const next = { ...prev }; delete next[id]; return next; });
    } catch (e) {
      if (e.response?.status === 409) {
        setConflictMsg(e.response.data?.detail || 'This incident has changed.');
        refetchAlerts();
      } else {
        setConflictMsg(`Could not resolve incident #${id}. Please try again.`);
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
  // Queue priority: escalated, then waiting (oldest first), then mine, then other units'.
  const byAge = (a, b) => new Date(a.created_at) - new Date(b.created_at);
  const unacknowledged = alerts
    .filter(a => a.outcome !== 'acknowledged')
    .sort((a, b) => Number(!!b.escalated) - Number(!!a.escalated) || byAge(a, b));
  const active = alerts
    .filter(a => a.outcome === 'acknowledged')
    .sort((a, b) => Number(b.responder_name === user.username) - Number(a.responder_name === user.username) || byAge(a, b));
  const queue = [...unacknowledged, ...active];

  const selected =
    alerts.find(a => a.id === selectedId) || unacknowledged[0] || active[0] || null;
  // Pin what is on screen, so a change elsewhere never swaps the incident under the dispatcher.
  if (selected && selected.id !== selectedId) setSelectedId(selected.id);
  const selectedIsUnacked = selected && selected.outcome !== 'acknowledged';
  const selectedIsMine = !!selected && !selectedIsUnacked && selected.responder_name === user.username;
  const nextStep = selected ? sopSteps.find(s => !selected.sop?.[s.key]) : null;
  const selectedDir = selected ? directionsUrl(selected.location) : null;
  const escalatedCount = unacknowledged.filter(a => a.escalated).length;
  const urgent = unacknowledged[0] || null;
  const unknown = queue.length === 0 && (loading || loadError);

  const select = (id) => {
    setSelectedId(id);
    setConfirmFalseId(null);
    setConfirmResolveId(null);
  };

  // Memoised on position only: the one-second ticker must not reset the map under the user.
  const loc = selected?.location;
  const markers = useMemo(() => (loc ? [{
    id: selected.id, lat: loc.lat, lng: loc.lng, type: selected.added ? selected.also_category : selected.category === 'danger' ? 'police' : selected.category,
    label: `Incident #${selected.id}`, sublabel: loc.address, meta: { Phone: loc.phone },
  }] : []), [selected?.id, selected?.category, selected?.also_category, loc?.lat, loc?.lng, loc?.address, loc?.phone]); // eslint-disable-line react-hooks/exhaustive-deps

  // "Review and accept": runs after the chosen incident has rendered.
  useEffect(() => {
    if (!focusAccept) return;
    acceptRef.current?.focus();
    acceptRef.current?.scrollIntoView({ block: 'center' });
  }, [focusAccept]);

  // Keys: move through the queue and accept. Nothing that closes an incident has a shortcut.
  const onKey = useRef(null);
  onKey.current = (e) => {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === 'Escape') { setConfirmFalseId(null); setConfirmResolveId(null); return; }
    if (keysOff || e.target.closest?.('input, textarea, select, .leaflet-container')) return;
    const key = e.key.toLowerCase();
    const inQueue = e.target === document.body || !!e.target.closest?.('.cad-queue');
    const step = key === 'j' || (key === 'arrowdown' && inQueue) ? 1
      : key === 'k' || (key === 'arrowup' && inQueue) ? -1 : 0;
    if (step && queue.length) {
      e.preventDefault();
      const at = queue.findIndex(a => a.id === selected?.id);
      const next = queue[Math.min(queue.length - 1, Math.max(0, at + step))];
      select(next.id);
      rowRefs.current.get(next.id)?.focus();
    } else if (key === 'a' && !e.repeat && selectedIsUnacked && acceptingId === null && confirmFalseId === null) {
      e.preventDefault();
      handleAcknowledge(selected.id);
    }
  };
  useEffect(() => {
    const listener = (e) => onKey.current(e);
    window.addEventListener('keydown', listener);
    return () => window.removeEventListener('keydown', listener);
  }, []);

  const toggleKeys = () => {
    try { localStorage.setItem(KEYS_KEY, keysOff ? '0' : '1'); } catch { /* storage unavailable */ }
    setKeysOff(!keysOff);
  };

  const connChip =
    connState === 'expired'
      ? { cls: 'conn conn-down', label: 'Session expired' }
      : connState === 'lost'
        ? { cls: 'conn conn-down', label: 'Reconnecting' }
        : { cls: 'conn', label: 'Live' };

  const toneOf = (a) => (a.outcome === 'acknowledged' ? 'held' : a.escalated ? 'escalated' : 'waiting');

  return (
    <div className="cad-feed">
      <div className="cad-head on-ink">
        <h1>Live incidents</h1>
        {/* No counts until a list has loaded: "0 waiting" would read as an all-clear. */}
        {!unknown && (
          <div className="cad-counts">
            <span><strong>{unacknowledged.length}</strong> waiting</span>
            {escalatedCount > 0 && <span><strong>{escalatedCount}</strong> escalated</span>}
            <span><strong>{active.length}</strong> accepted</span>
          </div>
        )}
        <div className="cad-head-side">
          <span className={connChip.cls} role="status">
            <Icon name={connState === 'ok' ? 'link-online' : 'state-saved-offline'} />
            {connChip.label}
          </span>
          {!unknown && <span>Updated {new Date(lastUpdate).toLocaleTimeString()}</span>}
          {alarmActive && (
            <button type="button" className="btn btn-outline" onClick={() => { setMute(true); silenceAlarm(); }}>
              <BellOff size={20} aria-hidden="true" /> Mute alarm
            </button>
          )}
          {!alarmActive && muted && (
            <button type="button" className="btn btn-outline" onClick={() => setMute(false)}>
              <BellRing size={20} aria-hidden="true" /> Alarm muted: turn on
            </button>
          )}
        </div>
      </div>

      {connState !== 'ok' && (
        <div className="banner is-lost on-ink" role="alert">
          <div className="what">
            <Icon name="state-saved-offline" />
            {connState === 'expired'
              ? 'Your session expired. Signing you out.'
              : 'Connection lost. New alerts may not appear. Reconnecting…'}
          </div>
        </div>
      )}

      {loadError && (
        <div className="banner is-error" role="alert">
          <div className="what"><Icon name="state-failed" />Could not load incidents. This list may be incomplete.</div>
          <button type="button" className="btn btn-outline" onClick={() => refetchAlerts(true)}>Try again</button>
        </div>
      )}

      {/* Stays until every alert is accepted, whether or not the alarm is muted. */}
      {urgent && (
        <div className={`banner cad-urgent ${urgent.escalated ? 'is-escalated' : 'is-waiting'}`}>
          <div>
            <div className="what" role="alert">
              <Icon name={urgent.escalated ? 'state-no-answer' : 'state-received'} />
              <span>
                {urgent.escalated && 'ESCALATED · '}
                {whatText(urgent)} · {urgent.location?.address || 'Unknown location'}
              </span>
            </div>
            <div>
              Waiting {duration(urgent.created_at, now)}
              {unacknowledged.length > 1 && ` · ${unacknowledged.length - 1} more waiting`}
            </div>
          </div>
          <button type="button" className="btn btn-outline" onClick={() => { select(urgent.id); setFocusAccept(n => n + 1); }}>
            Review and accept
          </button>
        </div>
      )}

      {conflictMsg && (
        <div className="banner" role="alert">
          <div className="what"><Icon name="state-accepted-other" />{conflictMsg}</div>
          <button type="button" className="btn btn-outline" onClick={() => setConflictMsg('')}>Dismiss</button>
        </div>
      )}

      <section className="panel cad-queue" aria-label="Incident queue">
        <h2 className="sr-only">{unknown ? 'Queue' : `Queue (${queue.length})`}</h2>
        <div className="queue-head" aria-hidden="true">
          <span>State</span><span>Where</span><span>Who</span><span>How</span><span>Open for</span>
        </div>
        <div className="queue-body">
          {loading ? (
            <StateNote icon="state-loading">Loading incidents…</StateNote>
          ) : queue.length === 0 ? (
            <StateNote icon={loadError || connState !== 'ok' ? 'state-unreachable' : 'state-empty'}>
              {loadError || connState !== 'ok'
                ? 'Incidents cannot be checked right now.'
                : `No active incidents. New alerts appear here${muted ? '. The alarm is muted.' : ' and sound an alarm.'}`}
            </StateNote>
          ) : (
            queue.map((a) => {
              const isSel = selected && selected.id === a.id;
              return (
                <button
                  key={a.id}
                  ref={(el) => { if (el) rowRefs.current.set(a.id, el); else rowRefs.current.delete(a.id); }}
                  type="button"
                  aria-current={isSel ? 'true' : undefined}
                  onClick={() => select(a.id)}
                  className={`qrow is-${toneOf(a)}${isSel ? ' is-selected' : ''}`}
                >
                  <span className="qrow-state"><StateTags alert={a} me={user.username} /></span>
                  <span className="qrow-where">
                    <strong>{a.location?.address || 'Unknown location'}</strong>
                    <span>{whatText(a)} · #{a.id}</span>
                    {answerLines(a).length > 0 && <span className="cad-answers">{answerLines(a).join(' · ')}</span>}
                  </span>
                  <span>{a.location?.owner_name || 'Unknown resident'}</span>
                  <span className="qrow-how">
                    <Icon name={isButton(a) ? 'action-call' : isDoor(a) ? 'state-door-open' : 'state-clap'} />{triggerText(a)}
                  </span>
                  <span className="qrow-time">
                    <span className="sr-only">{a.outcome !== 'acknowledged' ? 'Waiting' : 'Open'} </span>
                    {duration(a.created_at, now)}
                  </span>
                </button>
              );
            })
          )}
        </div>
      </section>

      <section className="panel cad-detail" aria-label="Selected incident">
        {/* key: a different incident starts fresh */}
        <div key={selected?.id ?? 'none'}>
          {!selected ? (
            <>
              <h2 className="sr-only">Incident</h2>
              <StateNote icon="state-empty">No incident selected.</StateNote>
            </>
          ) : (
            <>
              <div className={`incident-bar is-${toneOf(selected)}`}>
                <ServiceSign category={selected.added ? selected.also_category : selected.category} className="sign-large" />
                <div className="incident-title">
                  <div className="incident-meta">
                    <h2>Incident #{selected.id}</h2>
                    <span>
                      {selectedIsUnacked ? 'Not accepted' : `Accepted by ${selectedIsMine ? 'you' : selected.responder_name || 'a unit'}`}
                    </span>
                    <span>{selectedIsUnacked ? 'Waiting' : 'Open'} <strong>{duration(selected.created_at, now)}</strong></span>
                    <span>
                      Held by <strong>{selectedIsUnacked ? 'no unit yet' : selectedIsMine ? 'you' : selected.responder_name || 'a unit'}</strong>
                    </span>
                    {selected.stale && <span>Happened {clockTime(selected.timestamp || selected.created_at)}</span>}
                  </div>
                  <div className="incident-where">{selected.location?.address || 'Unknown location'}</div>
                  <h3>{whatText(selected)}</h3>
                  {isDoor(selected) && (
                    <p className="cad-door"><Icon name="state-door-open" /><span><strong>{DOOR_TEXT}.</strong> {doorNote(selected)}</span></p>
                  )}
                </div>
                <div className="cad-actions">
                  {selectedIsUnacked && (
                    <button ref={acceptRef} type="button" className="btn btn-primary btn-lg" aria-keyshortcuts={keysOff ? undefined : 'A'} disabled={acceptingId === selected.id} onClick={() => handleAcknowledge(selected.id)}>
                      <Icon name="state-accepted" />
                      {acceptingId === selected.id ? 'Accepting…' : 'Accept incident'}
                    </button>
                  )}
                  {selectedDir && (
                    <a className="btn btn-outline" href={selectedDir} target="_blank" rel="noopener noreferrer">
                      <Icon name="action-route" /> Directions
                    </a>
                  )}
                  {(selectedIsUnacked || selectedIsMine) && !selected.added && (
                    confirmFalseId === selected.id ? (
                      <span role="group" aria-label="Confirm false alarm" className="cad-confirm">
                        Close #{selected.id} as a false alarm?
                        <button type="button" className="btn btn-outline" autoFocus onClick={() => setConfirmFalseId(null)}>
                          Keep incident
                        </button>
                        <button type="button" className="btn btn-outline" onClick={() => handleFalseAlarm(selected.id)}>
                          Yes, false alarm
                        </button>
                      </span>
                    ) : (
                      <button type="button" className="btn btn-outline" onClick={() => { setConfirmResolveId(null); setConfirmFalseId(selected.id); }}>
                        <Icon name="state-false-alarm" /> Mark false alarm
                      </button>
                    )
                  )}
                </div>
              </div>

              {selectedIsMine && <ListenPanel incidentId={selected.id} />}

              <div className="cad-cols">
                <div className="cad-col">
                  <h3 className="col-title">Person</h3>
                  <div className="person-name">{selected.location?.owner_name || 'Unknown resident'}</div>
                  <PhoneNumber phone={selected.location?.phone} />
                  <DeviceState device={selected.device} />
                  <FalseAlarmHistory count={selected.false_alarms_30d} />
                  {answerLines(selected).length > 0 && (
                    <div className="cad-answers" role="status">
                      {answerLines(selected).map(line => <strong key={line}>{line}</strong>)}
                    </div>
                  )}
                  {selected.also_category && (
                    <div className="also">
                      <ServiceSign category={selected.also_category} />
                      <span>
                        {categoryName({ category: selected.also_category })} also alerted by the resident's answer
                        {selected.also_responder_name ? `: accepted by ${selected.also_responder_name}` : ': not accepted yet'}
                        {selected.added ? `. ${categoryName(selected)} keeps the incident and closes it.` : ''}
                      </span>
                    </div>
                  )}
                  <Helpers helpers={selected.helpers} />
                  {selected.modifier_phrase && <h3 className="col-title">Heard</h3>}
                  {selected.modifier_phrase && <div className="heard">“{selected.modifier_phrase}”</div>}
                  <div><span className="muted">Trigger:</span> {isButton(selected) ? 'Panic button pressed' : triggerText(selected)}</div>
                </div>

                <div className="cad-col">
                  {selectedIsMine && !selected.added && (
                    <div className="cad-steps">
                      <h3>{nextStep ? `Next: ${nextStep.label}` : 'All steps done. Resolve the incident.'}</h3>
                      <div>
                        {sopSteps.map((step, i) => {
                          const prevDone = i === 0 || selected.sop?.[sopSteps[i - 1].key];
                          return (
                            <label key={step.key} className={`cad-step${nextStep?.key === step.key ? ' is-next' : ''}`}>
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
                      <div className="muted">Ticks stay on this screen only and are lost on reload.</div>
                      <label htmlFor={`notes-${selected.id}`}>Resolution notes</label>
                      <textarea
                        id={`notes-${selected.id}`}
                        className="input-field"
                        rows={3}
                        placeholder="What happened, for the record"
                        value={notesDraft[selected.id] || ''}
                        onChange={e => setNotesDraft(prev => ({ ...prev, [selected.id]: e.target.value }))}
                      />
                      {confirmResolveId === selected.id && !nextStep ? (
                        <div role="group" aria-label="Confirm resolve" className="cad-confirm">
                          Resolve #{selected.id}?
                          <button type="button" className="btn btn-outline" autoFocus onClick={() => setConfirmResolveId(null)}>
                            Not yet
                          </button>
                          <button type="button" className="btn btn-primary" onClick={() => handleResolve(selected.id)}>
                            Yes, resolve
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          className="btn btn-primary"
                          disabled={!!nextStep}
                          onClick={() => { setConfirmFalseId(null); setConfirmResolveId(selected.id); }}
                        >
                          <Icon name="state-closed" /> Mark resolved
                        </button>
                      )}
                      {nextStep && <div className="muted">Tick every step to resolve.</div>}
                    </div>
                  )}
                  <h3 className="col-title">Timeline</h3>
                  <Timeline incident={selected} />
                </div>

                {markers.length > 0 && (
                  <div className="cad-map">
                    <BaseMap markers={markers} zoom={15} legend={false} pin="home" />
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </section>

      <div className="cad-keys">
        {!keysOff && (
          <span><kbd>↑</kbd> <kbd>↓</kbd> or <kbd>J</kbd> <kbd>K</kbd> move through the queue · <kbd>A</kbd> accept the open incident</span>
        )}
        <label><input type="checkbox" checked={!keysOff} onChange={toggleKeys} /> Keyboard shortcuts</label>
      </div>
    </div>
  );
}
