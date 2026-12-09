import { useState } from 'react';

// Client-side pagination state. The page is clamped when read, so a data
// refresh keeps the current page unless it no longer exists. Call resetPage()
// when a filter changes.
export default function usePagination(items, initialSize = 10) {
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(initialSize);
  const total = items.length;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const current = Math.min(page, totalPages);
  const start = (current - 1) * pageSize;
  return {
    pageItems: items.slice(start, start + pageSize),
    paginationProps: {
      total, page: current, pageSize,
      onPageChange: setPage,
      onPageSizeChange: (n) => { setPageSize(n); setPage(1); },
    },
    resetPage: () => setPage(1),
  };
}
