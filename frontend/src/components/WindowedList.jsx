const DEFAULT_LIMIT = 200;

export default function WindowedList({ items = [], limit = DEFAULT_LIMIT, renderItem, className = "", empty = null }) {
  if (!items.length) return empty;
  const visible = items.length > limit ? items.slice(-limit) : items;
  return (
    <div className={className}>
      {items.length > limit && (
        <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-800">
          Showing latest {limit} of {items.length} comments.
        </div>
      )}
      {visible.map(renderItem)}
    </div>
  );
}
