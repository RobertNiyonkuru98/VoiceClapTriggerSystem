import { useCallback, useEffect, useState } from 'react';
import axios from 'axios';
import StateNote from '../../components/StateNote';
import { useToast } from '../../components/ToastContext';

export default function Community() {
  const [people, setPeople] = useState(null);
  const [outbox, setOutbox] = useState(null); // null = not available on this server
  const [failed, setFailed] = useState(false);
  const toast = useToast();

  const load = useCallback(() => {
    axios.get('/api/admin/community')
      .then((res) => { setPeople(res.data); setFailed(false); })
      .catch(() => setFailed(true));
    axios.get('/api/admin/sms-outbox')
      .then((res) => setOutbox(res.data.messages))
      .catch(() => setOutbox(null));
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, 10000);
    return () => clearInterval(timer);
  }, [load]);

  const act = async (request, done) => {
    try {
      await request();
      toast.success(done);
    } catch (err) {
      toast.error(err.response?.data?.detail || 'That did not work');
    }
    load();
  };
  const setStatus = (p, status) => act(() => axios.patch(`/api/admin/community/${p.id}`, { status }), `${p.name} ${status}`);
  const remove = (p) => window.confirm(`Remove ${p.name}?`) && act(() => axios.delete(`/api/admin/community/${p.id}`), `${p.name} removed`);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Community first responders</h1>
          <p className="muted">Volunteers receive nothing until approved. They hear of health alerts in their sector.</p>
        </div>
      </div>

      <div className="panel">
        {!people ? (
          <StateNote icon={failed ? 'state-failed' : 'state-loading'}>{failed ? 'Could not load volunteers.' : 'Loading volunteers...'}</StateNote>
        ) : people.length === 0 ? (
          <StateNote icon="state-empty">No one has asked to join yet.</StateNote>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Community first responders">
            <table className="data-table">
              <thead>
                <tr><th>Name</th><th>Phone</th><th>Sector</th><th>Status</th><th>Actions</th></tr>
              </thead>
              <tbody>
                {people.map((p) => (
                  <tr key={p.id}>
                    <td data-label="Name"><strong>{p.name}</strong></td>
                    <td data-label="Phone" className="num">{p.phone}</td>
                    <td data-label="Sector">{p.sector}</td>
                    <td data-label="Status">{p.status === 'pending' ? 'Waiting for approval' : p.status === 'approved' ? 'Approved' : 'Suspended'}</td>
                    <td data-label="Actions">
                      <div className="row">
                        {p.status !== 'approved' && <button type="button" className="btn btn-primary" onClick={() => setStatus(p, 'approved')}>Approve</button>}
                        {p.status === 'approved' && <button type="button" className="btn btn-danger" onClick={() => setStatus(p, 'suspended')}>Suspend</button>}
                        <button type="button" className="btn btn-outline" onClick={() => remove(p)}>Remove</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {outbox && (
        <div className="panel">
          <div className="map-head">
            <h2>Simulated SMS outbox (demo only)</h2>
            <p className="muted">No text message is sent. Each link opens what that person would see.</p>
          </div>
          {outbox.length === 0 ? (
            <StateNote icon="state-empty">No messages since the server started.</StateNote>
          ) : (
            <ul aria-label="Simulated messages">
              {outbox.map((m) => {
                const url = m.text.match(/https?:\/\/\S+/)?.[0];
                return (
                  <li className="log-row" key={m.text}>
                    <strong>{m.to}</strong>
                    <span className="log-text">{m.text}</span>
                    {url && <a className="btn btn-outline" href={url} target="_blank" rel="noopener noreferrer">Open link</a>}
                    <time dateTime={m.at}>{new Date(m.at).toLocaleTimeString()}</time>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
