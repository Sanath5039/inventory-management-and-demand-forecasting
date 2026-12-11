import React from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';

export function Pagination({ page, currentPage, totalPages = 1, total = 0, pageSize = 15, onPageChange }) {
  const activePage = page ?? currentPage ?? 1;
  const count = typeof total === 'number' && !isNaN(total) ? total : 0;
  if (count <= 0) return null;

  const size = typeof pageSize === 'number' && !isNaN(pageSize) && pageSize > 0 ? pageSize : 15;
  const pages = typeof totalPages === 'number' && !isNaN(totalPages) && totalPages > 0 ? totalPages : 1;

  const start = Math.max(1, (activePage - 1) * size + 1);
  const end = Math.min(activePage * size, count);

  return (
    <div className="flex flex-col sm:flex-row items-center justify-between gap-4 py-4 px-2 border-t border-slate-200">
      <div className="text-xs text-slate-500">
        Showing <span className="font-semibold text-slate-900">{start}</span> to{' '}
        <span className="font-semibold text-slate-900">{end}</span> of{' '}
        <span className="font-semibold text-slate-900">{count}</span> items
      </div>

      <div className="flex items-center gap-2">
        <button
          onClick={() => onPageChange && onPageChange(activePage - 1)}
          disabled={activePage <= 1}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
        >
          <ChevronLeft className="h-4 w-4" />
          Previous
        </button>

        <span className="text-xs font-semibold text-slate-700 px-2">
          Page {activePage} of {pages}
        </span>

        <button
          onClick={() => onPageChange && onPageChange(activePage + 1)}
          disabled={activePage >= pages}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
        >
          Next
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
