export default function DataState({ loading, error, children }) {
  if (loading) return <div className="panel p-6 text-sm text-slate-600">Loading workspace...</div>;
  if (error) return <div className="panel border-accent/30 bg-red-50/70 p-4 text-sm font-medium text-accent">{error}</div>;
  return children;
}
