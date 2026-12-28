import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { PhoneNumber, Timeline } from './cadParts';
import { whatText } from './cadText';
import Icon from '../../components/Icon';
import ServiceSign from '../../components/ServiceSign';
import StateTag from '../../components/StateTag';
import StateNote from '../../components/StateNote';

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
    <div className="page">
      <div className="page-head">
        <h1>Incident history</h1>
        <input
          type="search"
          aria-label="Search by address or incident number"
          placeholder="Search address or number"
          className="input-field search"
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
      </div>

      {status === 'error' ? (
        <div className="banner is-error" role="alert">
          <div className="what"><Icon name="state-failed" />Could not load your history.</div>
          <button type="button" className="btn btn-outline" onClick={() => { setStatus('loading'); load(); }}>Try again</button>
        </div>
      ) : (
        <div className="panel">
          {note ? (
            <StateNote icon={status === 'loading' ? 'state-loading' : 'state-empty'}>{note}</StateNote>
          ) : (
            <div className="table-wrap" tabIndex={0} role="region" aria-label="Closed incidents">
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
                        <div className="with-sign">
                          <ServiceSign category={inc.category} />
                          <strong>#{inc.id} · {whatText(inc)}</strong>
                        </div>
                        {inc.outcome === 'resolved'
                          ? <StateTag state="closed">Resolved</StateTag>
                          : <StateTag state="false_alarm" />}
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
