import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { PhoneNumber, Timeline } from './cadParts';
import { whatText } from './cadText';

export default function IncidentHistory({ user }) {
  const [history, setHistory] = useState([]);
  const [status, setStatus] = useState('loading'); // 'loading' | 'ok' | 'error'
  const [search, setSearch] = useState('');

  const load = useCallback(() => (
    axios.get('/api/events?outcome=resolved,false_alarm')
      .then(res => {
        // Only the incidents this account accepted or closed.
        setHistory(res.data.filter(a => a.responder_name === user.username));
        setStatus('ok');
      })
      .catch(e => { console.error(e); setStatus('error'); })
  ), [user.username]);

  useEffect(() => { load(); }, [load]);

  const term = search.trim().toLowerCase();
  const filtered = history.filter(h =>
    h.location?.address?.toLowerCase().includes(term) ||
    h.id.toString().includes(term.replace('#', ''))
  );

  let note = null;
  if (status === 'loading') note = 'Loading history…';
  else if (filtered.length === 0) {
    note = term ? 'No incidents match your search.' : 'You have no closed incidents yet.';
  }

  return (
    <div>
      <div className="cad-head" style={{ marginBottom: 'var(--space-5)' }}>
        <h1>Incident history</h1>
        <input
          type="search"
          aria-label="Search by address or incident number"
          placeholder="Search address or number"
          className="input-field"
          style={{ maxWidth: 320 }}
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
      </div>

      {status === 'error' ? (
        <div className="cad-banner is-warn" role="alert">
          <div className="what">Could not load your history.</div>
          <button type="button" className="btn btn-outline" onClick={() => { setStatus('loading'); load(); }}>Try again</button>
        </div>
      ) : (
        <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
          {note ? (
            <div className="panel-note" role="status">{note}</div>
          ) : (
            <div style={{ overflowX: 'auto' }} tabIndex={0} role="region" aria-label="Closed incidents">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Incident</th>
                    <th>Location and caller</th>
                    <th>Timeline</th>
                    <th>Notes</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map(inc => (
                    <tr key={inc.id}>
                      <td data-label="Incident">
                        <strong>#{inc.id} · {whatText(inc)}</strong>
                        <div>{inc.outcome === 'resolved' ? 'Resolved' : 'False alarm'}</div>
                      </td>
                      <td data-label="Location and caller">
                        <div><strong>{inc.location?.address || 'Unknown location'}</strong></div>
                        {inc.location?.owner_name && <div className="muted">{inc.location.owner_name}</div>}
                        <PhoneNumber phone={inc.location?.phone} />
                      </td>
                      <td data-label="Timeline"><Timeline incident={inc} /></td>
                      <td data-label="Notes">{inc.responder_notes || <span className="muted">None</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
