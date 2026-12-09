import { ChevronLeft, ChevronRight } from 'lucide-react';

const PAGE_SIZES = [10, 25, 50];

export default function Pagination({ total, page, pageSize, onPageChange, onPageSizeChange }) {
  if (total === 0) return null;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const from = (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  const btn = { padding: '4px 10px', fontSize: '0.85rem' };
  return (
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '1rem', flexWrap: 'wrap', padding: '0.75rem 1.25rem', borderTop: '1px solid var(--border-color)', fontSize: '0.85rem', color: 'var(--text-muted)' }}>
      <span>Showing {from}-{to} of {total}</span>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
        <label style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          Rows
          <select
            className="input-field"
            style={{ width: 'auto', padding: '0.25rem 0.5rem' }}
            value={pageSize}
            onChange={e => onPageSizeChange(Number(e.target.value))}
          >
            {PAGE_SIZES.map(n => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <button className="btn btn-outline" style={btn} onClick={() => onPageChange(page - 1)} disabled={page <= 1} aria-label="Previous page">
          <ChevronLeft size={14} /> Prev
        </button>
        <span>Page {page} / {totalPages}</span>
        <button className="btn btn-outline" style={btn} onClick={() => onPageChange(page + 1)} disabled={page >= totalPages} aria-label="Next page">
          Next <ChevronRight size={14} />
        </button>
      </div>
    </div>
  );
}
