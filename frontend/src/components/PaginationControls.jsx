import { ChevronLeft, ChevronRight } from "lucide-react";

function visiblePages(current, total) {
  if (!total || total <= 1) return [];
  const start = Math.max(1, current - 2);
  const end = Math.min(total, current + 2);
  return Array.from({ length: end - start + 1 }, (_, index) => start + index);
}

export default function PaginationControls({
  page,
  onPrevious,
  onNext,
  onPageChange,
  onPageSizeChange,
  pageSizeOptions = [10, 20, 50, 100],
  className = "",
}) {
  if (!page?.count && !page?.hasPrevious && !page?.hasNext) return null;
  const currentPage = page.page || 1;
  const totalPages = page.totalPages || 1;
  const pages = visiblePages(currentPage, totalPages);
  const start = page.count ? ((currentPage - 1) * (page.pageSize || page.pageCount || 0)) + 1 : 0;
  const end = Math.min(page.count || 0, start + (page.pageCount || 0) - 1);

  return (
    <div className={`flex flex-col gap-3 border-t border-line bg-white px-3 py-3 text-sm sm:flex-row sm:flex-wrap sm:items-center sm:justify-between sm:px-4 ${className}`}>
      <div className="flex min-w-0 flex-col gap-2 font-semibold text-slate-500 sm:flex-row sm:flex-wrap sm:items-center sm:gap-3">
        <span>
          Showing {page.count ? `${start}-${end}` : 0} of {page.count || 0} records
        </span>
        {onPageSizeChange && (
          <label className="flex items-center gap-2">
            Records per page
            <select className="field !w-24 !py-1" value={page.pageSize || ""} onChange={(event) => onPageSizeChange(Number(event.target.value))}>
              {pageSizeOptions.map((value) => <option key={value} value={value}>{value}</option>)}
            </select>
          </label>
        )}
      </div>
      <div className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-2 sm:flex sm:flex-wrap">
        <button type="button" className="btn-secondary !w-auto" onClick={onPrevious} disabled={!page.hasPrevious}>
          <ChevronLeft size={16} /> Previous
        </button>
        <div className="flex min-w-0 justify-center gap-1 overflow-x-auto px-1 sm:contents">
          {pages.map((value) => (
            <button
              key={value}
              type="button"
              className={value === currentPage ? "btn-primary !w-auto min-w-10" : "btn-secondary !w-auto min-w-10"}
              onClick={() => onPageChange?.(value)}
              disabled={!onPageChange || value === currentPage}
            >
              {value}
            </button>
          ))}
        </div>
        <button type="button" className="btn-secondary !w-auto" onClick={onNext} disabled={!page.hasNext}>
          Next <ChevronRight size={16} />
        </button>
      </div>
    </div>
  );
}
