import { useEffect, useState } from "react";
import { ArrowLeft, LocateFixed, MapPin, Radar, ShieldCheck } from "lucide-react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import api from "../../api/client.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import StatCard from "../../components/StatCard.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";

function formatDateTime(value) {
  return value ? new Date(value).toLocaleString() : "—";
}

export default function OfficeLocationDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const routeState = useLocation().state;
  const [location, setLocation] = useState(routeState?.location || null);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(!routeState?.location);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    api.get(`/admin/attendance/locations/${id}/`)
      .then((res) => { if (alive) setLocation(res.data || res); })
      .catch((error) => { if (alive) setMessage(error.message || "Could not load office location."); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [id]);

  if (loading) {
    return <div className="panel p-6 text-sm font-semibold text-slate-600">Loading office location…</div>;
  }

  if (!location) {
    return <EmptyState title="Office location not found" message={message || "This saved office location could not be loaded."} />;
  }

  const mapsUrl = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${location.latitude},${location.longitude}`)}`;

  return <>
    <PageHeader
      eyebrow="Saved office location"
      title={location.name}
      description="These are the saved geofence details used when employees check in from office."
      actions={<button className="btn-secondary" onClick={() => navigate("/admin/attendance")}><ArrowLeft size={16} /> Back to attendance</button>}
    />
    {message && <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm font-semibold text-red-700">{message}</div>}
    <div className="grid gap-3 md:grid-cols-3">
      <StatCard label="Latitude" value={location.latitude} icon={MapPin} />
      <StatCard label="Longitude" value={location.longitude} icon={LocateFixed} tone="sky" />
      <StatCard label="Allowed Radius" value={`${location.allowed_radius_meters}m`} icon={Radar} tone="violet" />
    </div>
    <section className="panel mt-5 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-black text-ink">Location status</h2>
          <p className="mt-1 text-sm font-semibold text-slate-500">Created {formatDateTime(location.created_at)} · Updated {formatDateTime(location.updated_at)}</p>
        </div>
        <StatusBadge value={location.is_active ? "ACTIVE" : "INACTIVE"} />
      </div>
      <div className="mt-5 grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-line bg-slate-50 p-4">
          <div className="text-xs font-black uppercase tracking-wide text-slate-400">Coordinates</div>
          <div className="mt-2 font-mono text-sm font-bold text-ink">{location.latitude}, {location.longitude}</div>
        </div>
        <div className="rounded-lg border border-line bg-slate-50 p-4">
          <div className="text-xs font-black uppercase tracking-wide text-slate-400">Geofence</div>
          <div className="mt-2 text-sm font-bold text-ink">Employees must be within {location.allowed_radius_meters} meters.</div>
        </div>
      </div>
      <div className="mt-5 flex flex-wrap gap-2">
        <a className="btn-primary" href={mapsUrl} target="_blank" rel="noreferrer"><MapPin size={16} /> Open in Google Maps</a>
        <button className="btn-secondary" onClick={() => navigate("/admin/attendance", { state: { tab: "locations" } })}><ShieldCheck size={16} /> Manage locations</button>
      </div>
    </section>
  </>;
}
