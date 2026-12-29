import { useState, useEffect } from 'react';
import axios from 'axios';
import { Download } from 'lucide-react';
import ServiceSign from '../../components/ServiceSign';
import StateTag from '../../components/StateTag';
import StateNote from '../../components/StateNote';
import { serviceOf } from '../../components/services';
import { isUnsorted } from '../responder/cadText';
import Pagination from '../../components/Pagination';
import usePagination from '../../components/usePagination';
import { useToast } from '../../components/ToastContext';
import EscalatedBadge from '../../components/EscalatedBadge';
import { isDoor, DOOR_TEXT, isButton, outcomeLabel } from '../../components/alertText';

export default function AlertLogs() {
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filterCategory, setFilterCategory] = useState('');
  const toast = useToast();
  const { pageItems, paginationProps, resetPage } = usePagination(logs);

  useEffect(() => {
    fetchLogs();
  }, [filterCategory]);

  const fetchLogs = () => {
    setLoading(true);
    let url = '/api/events?limit=200';
    if (filterCategory) url += `&category=${filterCategory}`;
    
    axios.get(url)
      .then(res => setLogs(res.data))
      .catch(err => toast.error(err.response?.data?.detail || 'Failed to load event logs'))
      .finally(() => setLoading(false));
  };

  const exportCSV = () => {
    const headers = ['Timestamp', 'Category', 'Keyword', 'Outcome', 'Responder', 'Responded At', 'Notes'];
    const rows = logs.map(log => [
      new Date(log.timestamp).toLocaleString(),
      log.category || 'general',
      isButton(log) ? 'Button pressed' : isDoor(log) ? DOOR_TEXT : log.keyword || '',
      log.outcome || '',
      log.responder_name || '',
      log.responded_at ? new Date(log.responded_at).toLocaleString() : '',
      log.responder_notes || '',
    ]);
    const csv = [headers, ...rows]
      .map(r => r.map(v => `"${String(v).replace(/"/g, '""')}"`).join(','))
      .join('\n');
    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `mteas-logs-${new Date().toISOString().split('T')[0]}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success(`Exported ${logs.length} log${logs.length === 1 ? '' : 's'} to CSV`);
  };

  const STATE_OF = { activated: 'waiting', acknowledged: 'other', resolved: 'closed' };
  const note = loading ? 'Loading logs...' : logs.length === 0 ? 'No records found.' : null;

  return (
    <div className="page">
      <div className="page-head">
        <h1>Event Audit Logs</h1>
        <button type="button" className="btn btn-outline" onClick={exportCSV} disabled={logs.length === 0}>
          <Download size={20} aria-hidden="true" /> Export CSV
        </button>
      </div>

      <label className="row">
        <strong>Category</strong>
        <select
          className="input-field search"
          value={filterCategory}
          onChange={(e) => { setFilterCategory(e.target.value); resetPage(); }}
        >
          <option value="">All Categories</option>
          <option value="health">Health</option>
          <option value="fire">Fire</option>
          <option value="police">Police / Danger</option>
        </select>
      </label>

      <div className="panel">
        {note ? (
          <StateNote icon={loading ? 'state-loading' : 'state-empty'}>{note}</StateNote>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Event logs">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Category</th>
                  <th>Detected Keyword</th>
                  <th>Outcome</th>
                  <th>Responder</th>
                  <th>Responded At</th>
                  <th>Notes</th>
                </tr>
              </thead>
              <tbody>
                {pageItems.map(log => (
                  <tr key={log.id}>
                    <td data-label="Timestamp">{new Date(log.timestamp).toLocaleString()}</td>
                    <td data-label="Category">
                      {serviceOf(log.category)
                        ? <ServiceSign category={log.category} word />
                        : <strong>{isUnsorted(log.category) ? 'Unsorted' : log.category}</strong>}
                    </td>
                    <td data-label="Detected Keyword">{isButton(log) ? 'Button pressed' : isDoor(log) ? DOOR_TEXT : `"${log.keyword}"`}</td>
                    <td data-label="Outcome">
                      <StateTag state={STATE_OF[log.outcome] || log.outcome}>{outcomeLabel(log.outcome)}</StateTag>
                      {log.escalated && <> <EscalatedBadge /></>}
                    </td>
                    <td data-label="Responder">{log.responder_name || '-'}</td>
                    <td data-label="Responded At">{log.responded_at ? new Date(log.responded_at).toLocaleTimeString() : '-'}</td>
                    <td data-label="Notes">{log.responder_notes || '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pagination {...paginationProps} />
      </div>
    </div>
  );
}
