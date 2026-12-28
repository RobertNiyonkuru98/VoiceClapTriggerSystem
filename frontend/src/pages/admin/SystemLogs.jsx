import { useState, useEffect } from 'react';
import axios from 'axios';
import { RefreshCcw } from 'lucide-react';
import Icon from '../../components/Icon';
import StateNote from '../../components/StateNote';
import Pagination from '../../components/Pagination';
import usePagination from '../../components/usePagination';
import { useToast } from '../../components/ToastContext';

const SEVERITY_ICONS = { INFO: 'state-received', WARN: 'state-failed', ERROR: 'state-stop' };

export default function SystemLogs() {
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [severity, setSeverity] = useState('');
  const toast = useToast();
  const { pageItems, paginationProps, resetPage } = usePagination(logs);

  const fetchLogs = () => {
    setLoading(true);
    const params = severity ? `?severity=${severity}` : '';
    axios.get(`/api/admin/logs${params}`)
      .then(r => setLogs(r.data))
      .catch(err => { setLogs([]); toast.error(err.response?.data?.detail || 'Failed to load system logs'); })
      .finally(() => setLoading(false));
  };

  useEffect(() => { fetchLogs(); }, [severity]); // eslint-disable-line

  return (
    <div className="page">
      <div className="page-head">
        <h1>System Logs</h1>
        <button type="button" className="btn btn-outline" onClick={fetchLogs}>
          <RefreshCcw size={18} aria-hidden="true" /> Refresh
        </button>
      </div>
      <p className="muted">Structured server-side event log — auth events, dispatch activity, and system errors.</p>

      <div className="tabs" role="group" aria-label="Severity filter">
        {['', 'INFO', 'WARN', 'ERROR'].map(s => (
          <button key={s} type="button" className="btn btn-outline" aria-pressed={severity === s} onClick={() => { setSeverity(s); resetPage(); }}>
            {s || 'All'}
          </button>
        ))}
      </div>

      <div className="panel">
        {loading ? (
          <StateNote icon="state-loading">Loading logs…</StateNote>
        ) : logs.length === 0 ? (
          <StateNote icon="state-empty">No log entries found.</StateNote>
        ) : (
          pageItems.map(log => (
            <div key={log.id} className="log-row">
              <span className={`tag severity tag-${log.severity}`}>
                <Icon name={SEVERITY_ICONS[log.severity] || SEVERITY_ICONS.INFO} />
                {log.severity}
              </span>
              <div className="log-text">
                <div className="muted">{log.source}</div>
                <div>{log.message}</div>
              </div>
              <time dateTime={log.ts}>
                {new Date(log.ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                <br />
                {new Date(log.ts).toLocaleDateString()}
              </time>
            </div>
          ))
        )}
        <Pagination {...paginationProps} />
      </div>
    </div>
  );
}
