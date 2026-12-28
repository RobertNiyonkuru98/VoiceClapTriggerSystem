import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import Icon from '../../components/Icon';
import ServiceSign from '../../components/ServiceSign';
import StateTag from '../../components/StateTag';
import StateNote from '../../components/StateNote';
import { isButton, triggerText } from '../../components/alertText';
import { whatText, duration, categoryName, answerLines } from '../responder/cadText';

// Read only: the control room watches. No alarm and no Accept; responders act.
const SERVICES = ['fire', 'health', 'police', 'danger'];
const addedWaiting = (a) => !!a.also_category && !a.also_responder_name;
const isOpen = (a) => a.outcome === 'activated' || (a.outcome === 'acknowledged' && addedWaiting(a));
const RECONNECT_MAX_MS = 30000;

export default function LiveNow({ setUser }) {
  const [alerts, setAlerts] = useState([]);
  const [status, setStatus] = useState('loading'); // 'loading' | 'ok' | 'error'
  const [conn, setConn] = useState('ok'); // 'ok' | 'lost' | 'expired'
  const [now, setNow] = useState(() => Date.now());
  const [updated, setUpdated] = useState(() => Date.now());

  const load = useCallback(() => (
    axios.get('/api/events?outcome=activated,acknowledged&limit=200')
      .then(res => {
        setAlerts(prev => res.data.map(a => ({
          ...a, escalated: a.escalated === true || prev.some(p => p.id === a.id && p.escalated),
        })));
        setStatus('ok');
        setUpdated(Date.now());
      })
      .catch(e => { console.error(e); setStatus('error'); })
  ), []);

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    const wsBase = import.meta.env.VITE_WS_URL || 'ws://localhost:8000';
    let ws = null;
    let closedByUs = false;
    let attempt = 0;
    let retry = null;

    const connect = () => {
      ws = new WebSocket(`${wsBase}/ws/responder`);
      const mine = ws;
      mine.onopen = () => mine.send(JSON.stringify({ type: 'auth', token: localStorage.getItem('token') }));
      mine.onclose = (ev) => {
        if (closedByUs || mine !== ws) return;
        if (ev.code === 4401) {
          setConn('expired');
          localStorage.removeItem('token');
          delete axios.defaults.headers.common['Authorization'];
          retry = setTimeout(() => setUser && setUser(null), 2500);
          return;
        }
        setConn('lost');
        retry = setTimeout(connect, Math.min(RECONNECT_MAX_MS, 1000 * 2 ** attempt));
        attempt += 1;
      };
      mine.onmessage = (event) => {
        const data = JSON.parse(event.data);
        setUpdated(Date.now());
        if (data.type === 'auth_ok') {
          const wasDown = attempt > 0;
          attempt = 0;
          setConn('ok');
          if (wasDown) load();
        } else if (data.type === 'emergency_alert') {
          setAlerts(prev => prev.some(a => a.id === data.id) ? prev : [data, ...prev]);
        } else if (data.type === 'status_update') {
          setAlerts(prev => data.outcome === 'resolved' || data.outcome === 'false_alarm'
            ? prev.filter(a => a.id !== data.id)
            : prev.map(a => a.id === data.id
              ? { ...a, outcome: data.outcome, responder_name: data.responder_name, responded_at: data.responded_at }
              : a));
        } else if (data.type === 'answers') {
          const { type: _type, id, ...fields } = data;
          setAlerts(prev => prev.map(a => a.id === id ? { ...a, ...fields } : a));
        } else if (data.type === 'escalation') {
          setAlerts(prev => prev.map(a => a.id === data.id ? { ...a, escalated: true } : a));
        }
      };
    };
    connect();
    load();
    return () => { closedByUs = true; clearTimeout(retry); if (ws) ws.close(); };
  }, [load, setUser]);

  const escalated = (a) => a.outcome === 'activated' && !!a.escalated;
  const open = alerts
    .filter(isOpen)
    .sort((a, b) => Number(escalated(b)) - Number(escalated(a)) || new Date(a.created_at) - new Date(b.created_at));
  const escalatedCount = open.filter(escalated).length;
  const unknown = open.length === 0 && status !== 'ok';

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Live now</h1>
          <p className="muted">Alerts nobody has accepted yet. View only: responders accept from their own desk.</p>
        </div>
        <div className="live-conn">
          {!unknown && <span><strong>{open.length - escalatedCount}</strong> waiting</span>}
          {!unknown && <span><strong>{escalatedCount}</strong> escalated</span>}
          <span className={`conn ${conn === 'ok' ? '' : 'conn-down'}`} role="status">
            <Icon name={conn === 'ok' ? 'link-online' : 'state-saved-offline'} />
            {conn === 'expired' ? 'Session expired' : conn === 'lost' ? 'Reconnecting' : 'Live'}
          </span>
          {!unknown && <span>Updated {new Date(updated).toLocaleTimeString()}</span>}
        </div>
      </div>

      {conn !== 'ok' && (
        <div className="banner is-lost on-ink" role="alert">
          <div className="what">
            <Icon name="state-saved-offline" />
            {conn === 'expired' ? 'Your session expired. Signing you out.' : 'Connection lost. This list may be out of date. Reconnecting…'}
          </div>
        </div>
      )}
      {status === 'error' && (
        <div className="banner is-error" role="alert">
          <div className="what"><Icon name="state-failed" />Could not load alerts.</div>
          <button type="button" className="btn btn-outline" onClick={() => { setStatus('loading'); load(); }}>Retry</button>
        </div>
      )}

      <div className="panel">
        {status === 'loading' && open.length === 0 ? (
          <StateNote icon="state-loading">Loading alerts.</StateNote>
        ) : open.length === 0 ? (
          <StateNote icon={unknown || conn !== 'ok' ? 'state-unreachable' : 'state-empty'}>
            {unknown || conn !== 'ok' ? 'Alerts cannot be checked right now.' : 'No alerts waiting.'}
          </StateNote>
        ) : (
          <table className="data-table" aria-label="Waiting and escalated alerts">
            <thead>
              <tr><th>State</th><th>Service</th><th>Where</th><th>Who</th><th>How</th><th>Open for</th></tr>
            </thead>
            <tbody>
              {open.map(a => (
                <tr key={a.id} className={escalated(a) ? 'is-escalated' : 'is-waiting'}>
                  <td data-label="State"><StateTag state={escalated(a) ? 'escalated' : 'waiting'} /></td>
                  <td data-label="Service">
                    <div className="with-sign">
                      {SERVICES.includes(a.category) && <ServiceSign category={a.category} />}
                      <strong>{whatText(a)}</strong>
                    </div>
                    {a.also_category && (
                      <div>
                        {a.outcome === 'acknowledged' && `Accepted by ${a.responder_name || 'a unit'}. `}
                        {categoryName({ category: a.also_category })} also alerted: {a.also_responder_name ? `accepted by ${a.also_responder_name}` : 'not accepted yet'}
                      </div>
                    )}
                  </td>
                  <td data-label="Where">
                    <strong>{a.location?.address || 'Unknown location'}</strong>
                    <div>#{a.id}</div>
                    {answerLines(a).length > 0 && <div><strong>{answerLines(a).join(' · ')}</strong></div>}
                  </td>
                  <td data-label="Who">
                    {a.location?.owner_name || 'Unknown resident'}
                    {a.location?.phone && <div className="num">{a.location.phone}</div>}
                  </td>
                  <td data-label="How">{isButton(a) ? 'Button pressed' : triggerText(a)}</td>
                  <td data-label="Open for" className="num"><strong>{duration(a.created_at, now)}</strong></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
