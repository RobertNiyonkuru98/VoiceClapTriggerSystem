import { ChevronLeft, ChevronRight } from 'lucide-react';

const PAGE_SIZES = [10, 25, 50];

export default function Pagination({ total, page, pageSize, onPageChange, onPageSizeChange }) {
  if (total === 0) return null;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const from = (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  return (
    <div className="pager">
      <span>Showing {from}-{to} of {total}</span>
      <div className="pager-controls">
        <label className="pager-rows">
          Rows
          <select className="input-field" value={pageSize} onChange={e => onPageSizeChange(Number(e.target.value))}>
            {PAGE_SIZES.map(n => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <button className="btn btn-outline" onClick={() => onPageChange(page - 1)} disabled={page <= 1} aria-label="Previous page">
          <ChevronLeft size={18} aria-hidden="true" /> Previous
        </button>
        <span>Page {page} / {totalPages}</span>
        <button className="btn btn-outline" onClick={() => onPageChange(page + 1)} disabled={page >= totalPages} aria-label="Next page">
          Next <ChevronRight size={18} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}
