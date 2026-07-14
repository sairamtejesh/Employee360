import { useEffect, useState } from "react";
import { BarChart3, Check, Pencil, Plus, Radio, Trash2, Utensils, X } from "lucide-react";
import api from "../../api/client.js";
import StatusBadge from "../../components/StatusBadge.jsx";
import StatCard from "../../components/StatCard.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const emptyForm = {
  table_number: "",
  table_name: "",
  total_seats: 4,
  floor: "Ground Floor",
  zone: "",
  status: "ACTIVE",
  position_x: 0,
  position_y: 0,
};

const resultsOf = (payload) => payload?.data?.results || payload?.data || [];
const bookingTime = (booking) => `${String(booking.start_time || "").slice(0, 5)} - ${String(booking.end_time || "").slice(0, 5)}`;

export default function AdminCafeteria() {
  const alert = useSweetAlert();
  const [tables, setTables] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [dashboard, setDashboard] = useState({});
  const [form, setForm] = useState(emptyForm);
  const [editing, setEditing] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const load = async () => {
    setError("");
    try {
      const [tablesRes, bookingsRes, dashboardRes] = await Promise.all([
        api.get("/admin/cafeteria/tables/", { params: { page_size: 100 } }),
        api.get("/admin/cafeteria/bookings/", { params: { page_size: 10 } }),
        api.get("/admin/cafeteria/dashboard/"),
      ]);
      setTables(resultsOf(tablesRes));
      setBookings(resultsOf(bookingsRes));
      setDashboard(dashboardRes.data || {});
    } catch (err) {
      setError(err.message || "Could not load cafeteria data.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const timer = window.setInterval(load, 30000);
    const refresh = () => load();
    window.addEventListener("employee360:cafeteria.update", refresh);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("employee360:cafeteria.update", refresh);
    };
  }, []);

  const startEdit = (table) => {
    setEditing(table.id);
    setForm({
      table_number: table.table_number,
      table_name: table.table_name,
      total_seats: table.total_seats,
      floor: table.floor,
      zone: table.zone || "",
      status: table.status,
      position_x: table.position_x || 0,
      position_y: table.position_y || 0,
    });
  };

  const resetForm = () => {
    setEditing(null);
    setForm(emptyForm);
  };

  const saveTable = async (event) => {
    event.preventDefault();
    setSaving(true);
    const payload = {
      ...form,
      table_number: Number(form.table_number),
      total_seats: Number(form.total_seats),
      position_x: Number(form.position_x || 0),
      position_y: Number(form.position_y || 0),
    };
    try {
      if (editing) {
        await api.put(`/admin/cafeteria/tables/${editing}/`, payload);
        await alert.success("Table updated", "Cafeteria table details were saved.");
      } else {
        await api.post("/admin/cafeteria/tables/", payload);
        await alert.success("Table created", "The new cafeteria table is ready for bookings.");
      }
      resetForm();
      load();
    } catch (err) {
      alert.error("Could not save table", err.message || "Please check the table details.");
    } finally {
      setSaving(false);
    }
  };

  const deleteTable = async (table) => {
    const confirmed = await alert.confirm("Delete cafeteria table?", "Upcoming bookings will cause the table to be disabled instead.", "Delete");
    if (!confirmed) return;
    try {
      await api.delete(`/admin/cafeteria/tables/${table.id}/`);
      await alert.success("Table updated", "Cafeteria table availability was updated.");
      load();
    } catch (err) {
      alert.error("Could not delete table", err.message || "Please try again.");
    }
  };

  const cancelBooking = async (booking) => {
    const confirmed = await alert.confirm("Cancel this booking?", "All participants will be notified.", "Cancel booking");
    if (!confirmed) return;
    try {
      await api.delete(`/admin/cafeteria/bookings/${booking.id}/`);
      await alert.success("Booking cancelled", "Participants have been notified.");
      load();
    } catch (err) {
      alert.error("Could not cancel booking", err.message || "Please try again.");
    }
  };

  return (
    <div className="space-y-5">
      <div className="employee-hero overflow-hidden rounded-lg border border-white/80 p-5 shadow-sm md:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <div className="text-xs font-bold uppercase text-brand">Cafeteria management</div>
            <h1 className="mt-2 text-2xl font-black text-ink md:text-4xl">Tables and reservations</h1>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">Create tables, manage capacity and status, and override bookings when needed.</p>
          </div>
          <div className="rounded-md border border-sky-200 bg-sky-50 px-4 py-3 text-sm font-black text-sky-800">
            <Utensils className="mr-2 inline" size={16} /> {tables.length} configured tables
          </div>
        </div>
      </div>

      {error && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm font-semibold text-accent">{error}</div>}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Today's Bookings" value={dashboard.today_bookings || 0} icon={Utensils} tone="brand" hint="Confirmed reservations" />
        <StatCard label="Seat Occupancy" value={`${dashboard.live_occupancy_percent || 0}%`} icon={Radio} tone="sky" hint={`${dashboard.booked_seats || 0} seats booked`} />
        <StatCard label="Available Seats" value={dashboard.available_seats || 0} icon={Check} tone="brand" hint={`${dashboard.total_capacity || 0} total seats`} />
        <StatCard label="Cancelled" value={dashboard.cancelled_bookings || 0} icon={X} tone="accent" hint="Today's cancellations" />
      </div>

      <div className="panel p-4 md:p-5">
        <div className="mb-4 flex items-center gap-2">
          <BarChart3 size={18} className="text-brand" />
          <h2 className="font-black text-ink">Analytics</h2>
        </div>
        <div className="grid gap-3 md:grid-cols-3">
          <div className="rounded-md border border-line bg-slate-50 p-4">
            <div className="text-xs font-black uppercase text-slate-400">Peak hour</div>
            <div className="mt-2 text-2xl font-black text-ink">{dashboard.peak_hour || "-"}</div>
          </div>
          <div className="rounded-md border border-line bg-slate-50 p-4">
            <div className="text-xs font-black uppercase text-slate-400">Active tables</div>
            <div className="mt-2 text-2xl font-black text-ink">{dashboard.active_tables || 0}</div>
          </div>
          <div className="rounded-md border border-line bg-slate-50 p-4">
            <div className="text-xs font-black uppercase text-slate-400">Booked seats</div>
            <div className="mt-2 text-2xl font-black text-ink">{dashboard.booked_seats || 0}</div>
          </div>
        </div>
        <div className="mt-4 h-3 overflow-hidden rounded-full bg-slate-100">
          <div className="h-full rounded-full bg-brand transition-all" style={{ width: `${Math.min(dashboard.live_occupancy_percent || 0, 100)}%` }} />
        </div>
      </div>

      <div className="grid gap-5 xl:grid-cols-[22rem_minmax(0,1fr)]">
        <form className="panel p-4 md:p-5" onSubmit={saveTable}>
          <div className="flex items-center justify-between gap-3">
            <h2 className="font-black text-ink">{editing ? "Edit table" : "Create table"}</h2>
            {editing && <button className="btn-secondary !w-auto" type="button" onClick={resetForm}><X size={15} /> Clear</button>}
          </div>
          <div className="mt-4 grid gap-3">
            <label className="text-sm font-bold text-slate-600">Table number<input className="field mt-1" type="number" min="1" value={form.table_number} onChange={(e) => setForm({ ...form, table_number: e.target.value })} required /></label>
            <label className="text-sm font-bold text-slate-600">Table name<input className="field mt-1" value={form.table_name} onChange={(e) => setForm({ ...form, table_name: e.target.value })} required /></label>
            <label className="text-sm font-bold text-slate-600">Seats<input className="field mt-1" type="number" min="1" value={form.total_seats} onChange={(e) => setForm({ ...form, total_seats: e.target.value })} /></label>
            <label className="text-sm font-bold text-slate-600">Floor<input className="field mt-1" value={form.floor} onChange={(e) => setForm({ ...form, floor: e.target.value })} required /></label>
            <label className="text-sm font-bold text-slate-600">Zone<input className="field mt-1" value={form.zone} onChange={(e) => setForm({ ...form, zone: e.target.value })} /></label>
            <label className="text-sm font-bold text-slate-600">Status<select className="field mt-1" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}><option value="ACTIVE">Active</option><option value="INACTIVE">Inactive</option></select></label>
            <button className="btn-primary" disabled={saving}>{editing ? <Check size={16} /> : <Plus size={16} />} {saving ? "Saving..." : editing ? "Save changes" : "Create table"}</button>
          </div>
        </form>

        <div className="panel overflow-hidden">
          <div className="border-b border-line p-4">
            <h2 className="font-black text-ink">Configured tables</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="table-head"><tr><th className="p-3">Table</th><th>Seats</th><th>Floor</th><th>Zone</th><th>Status</th><th>Actions</th></tr></thead>
              <tbody>
                {tables.map((table) => (
                  <tr key={table.id} className="table-row">
                    <td className="p-3 font-bold">#{table.table_number} {table.table_name}</td>
                    <td>{table.total_seats}</td>
                    <td>{table.floor}</td>
                    <td>{table.zone || "-"}</td>
                    <td><StatusBadge value={table.status} /></td>
                    <td>
                      <div className="flex gap-2">
                        <button className="btn-secondary !w-auto" onClick={() => startEdit(table)} type="button"><Pencil size={15} /></button>
                        <button className="btn-danger !w-auto" onClick={() => deleteTable(table)} type="button"><Trash2 size={15} /></button>
                      </div>
                    </td>
                  </tr>
                ))}
                {!tables.length && !loading && <tr><td className="p-4 text-sm font-semibold text-slate-500" colSpan="6">No cafeteria tables configured.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="panel overflow-hidden">
        <div className="border-b border-line p-4">
          <h2 className="font-black text-ink">Recent bookings</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="table-head"><tr><th className="p-3">Employee</th><th>Table</th><th>Date</th><th>Time</th><th>Seats</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>
              {bookings.map((booking) => (
                <tr key={booking.id} className="table-row">
                  <td className="p-3 font-bold">{booking.booked_by?.full_name}</td>
                  <td>{booking.table?.table_name}</td>
                  <td>{booking.booking_date}</td>
                  <td>{bookingTime(booking)}</td>
                  <td>{booking.seats_reserved}</td>
                  <td><StatusBadge value={booking.booking_status} /></td>
                  <td>{booking.booking_status === "BOOKED" ? <button className="btn-secondary !w-auto" onClick={() => cancelBooking(booking)} type="button">Cancel</button> : "-"}</td>
                </tr>
              ))}
              {!bookings.length && <tr><td className="p-4 text-sm font-semibold text-slate-500" colSpan="7">No bookings yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
