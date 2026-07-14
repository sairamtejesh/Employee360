import { useEffect, useMemo, useState } from "react";
import { CalendarDays, ChevronDown, ChevronLeft, ChevronRight, Clock3, Grid2X2, List, Minus, Plus, RefreshCw, Sparkles, Trash2, UserRound, Utensils } from "lucide-react";
import api from "../../api/client.js";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const todayIso = () => {
  const date = new Date();
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
};

const resultsOf = (payload) => payload?.data?.results || payload?.data || [];

const timeLabel = (value) => {
  const [hours, minutes] = String(value || "").slice(0, 5).split(":").map(Number);
  if (!Number.isFinite(hours)) return "--";
  return `${hours % 12 || 12}:${String(minutes || 0).padStart(2, "0")} ${hours >= 12 ? "PM" : "AM"}`;
};

const shortDate = () => new Date().toLocaleDateString("en-IN", { weekday: "short", day: "2-digit", month: "short", year: "numeric" });

const statusMeta = {
  AVAILABLE: { label: "Available", dot: "bg-emerald-500", pill: "border-emerald-200 bg-emerald-50 text-emerald-700", card: "border-emerald-300 bg-emerald-50/40", bar: "bg-emerald-500" },
  FEW_LEFT: { label: "Almost Full", dot: "bg-orange-500", pill: "border-orange-200 bg-orange-50 text-orange-700", card: "border-orange-300 bg-orange-50/35", bar: "bg-orange-500" },
  FULL: { label: "Full", dot: "bg-red-500", pill: "border-red-200 bg-red-50 text-red-700", card: "border-red-200 bg-red-50/30", bar: "bg-red-500" },
  WAITING: { label: "Opens Soon", dot: "bg-blue-500", pill: "border-blue-200 bg-blue-50 text-blue-700", card: "border-blue-200 bg-blue-50/35", bar: "bg-blue-500" },
  PAST: { label: "Closed", dot: "bg-slate-500", pill: "border-slate-200 bg-slate-50 text-slate-500", card: "border-slate-200 bg-slate-50", bar: "bg-slate-400" },
  INACTIVE: { label: "Closed", dot: "bg-slate-500", pill: "border-slate-200 bg-slate-50 text-slate-500", card: "border-slate-200 bg-slate-50", bar: "bg-slate-400" },
};

function slotRange(slot) {
  return `${timeLabel(slot.start_time)} - ${timeLabel(slot.end_time)}`;
}

function occupancy(table) {
  return Math.round((Number(table.booked_seats || 0) / Math.max(Number(table.capacity || 0), 1)) * 100);
}

function canBook(table, slot) {
  return ["AVAILABLE", "FEW_LEFT"].includes(table.status) && table.available_seats > 0 && !slot.is_past && slot.booking_open !== false;
}

function isSlotBookable(slot) {
  return !!slot && !slot.is_past && slot.tables.some((table) => canBook(table, slot));
}

function slotMeta(slot) {
  if (!slot || slot.is_past) return statusMeta.PAST;
  const availability = slot.tables.reduce((acc, table) => acc + Number(table.available_seats || 0), 0);
  if (slot.booking_open === false) return statusMeta.WAITING;
  return availability > 0 && isSlotBookable(slot) ? statusMeta.AVAILABLE : statusMeta.FULL;
}

const defaultSettings = {
  booking_unlock_time: "11:00",
  lunch_start_time: "12:00",
  lunch_end_time: "15:30",
  slot_duration_minutes: 40,
  break_duration_minutes: 5,
};

function settingsFromSlot(slot) {
  if (!slot) return null;
  return {
    booking_unlock_time: slot.booking_unlock_time,
    lunch_start_time: slot.lunch_start_time,
    lunch_end_time: slot.lunch_end_time,
    slot_duration_minutes: slot.slot_duration_minutes,
    break_duration_minutes: slot.break_duration_minutes,
  };
}

function normalizeSettings(data = {}) {
  return {
    ...defaultSettings,
    ...data,
    booking_unlock_time: String(data.booking_unlock_time || defaultSettings.booking_unlock_time).slice(0, 5),
    lunch_start_time: String(data.lunch_start_time || defaultSettings.lunch_start_time).slice(0, 5),
    lunch_end_time: String(data.lunch_end_time || defaultSettings.lunch_end_time).slice(0, 5),
    slot_duration_minutes: Number(data.slot_duration_minutes || defaultSettings.slot_duration_minutes),
    break_duration_minutes: Number(data.break_duration_minutes ?? defaultSettings.break_duration_minutes),
  };
}

function Counter({ value, min, max, disabled, onChange }) {
  return (
    <div className="flex items-center gap-2">
      <button className="grid h-9 w-9 place-items-center rounded-md border border-line bg-white text-ink disabled:opacity-40" type="button" disabled={disabled || value <= min} onClick={() => onChange(Math.max(min, value - 1))}>
        <Minus size={15} />
      </button>
      <div className="grid h-9 min-w-10 place-items-center rounded-md bg-white text-sm font-black text-ink">{value}</div>
      <button className="grid h-9 w-9 place-items-center rounded-md border border-line bg-white text-ink disabled:opacity-40" type="button" disabled={disabled || value >= max} onClick={() => onChange(Math.min(max, value + 1))}>
        <Plus size={15} />
      </button>
    </div>
  );
}

function TableCard({ table, slot, selected, seats, partySize, setSelected, submit, saving }) {
  const meta = statusMeta[table.status] || statusMeta.INACTIVE;
  const available = canBook(table, slot);
  const isSelected = selected?.slot_id === slot.slot_id && selected?.table_id === table.table_id;
  const selectedSeats = isSelected ? seats : Math.min(Math.max(partySize, 1), Math.max(table.available_seats, 1));
  const percent = occupancy(table);
  const setSeats = (nextSeats) => setSelected({ slot_id: slot.slot_id, table_id: table.table_id, seats: nextSeats });

  return (
    <div className={`rounded-lg border p-4 shadow-sm ${meta.card} ${available ? "" : "opacity-70"}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <Utensils size={18} className={table.status === "FEW_LEFT" ? "text-orange-600" : table.status === "FULL" ? "text-red-600" : "text-emerald-700"} />
            <h3 className="truncate text-base font-black text-ink">#{table.table_number} {table.table_name}</h3>
          </div>
        </div>
        <span className={`shrink-0 rounded-full border px-3 py-1 text-xs font-black ${meta.pill}`}>{meta.label}</span>
      </div>

      <div className="mt-5 grid grid-cols-3 divide-x divide-line rounded-md bg-white/60 py-3 text-center">
        <div><div className="text-xs font-semibold text-slate-500">Capacity</div><div className="mt-1 text-xl font-black text-blue-700">{table.capacity}</div></div>
        <div><div className="text-xs font-semibold text-slate-500">Booked</div><div className="mt-1 text-xl font-black text-orange-600">{table.booked_seats}</div></div>
        <div><div className="text-xs font-semibold text-slate-500">Available</div><div className={`mt-1 text-xl font-black ${table.available_seats ? "text-emerald-700" : "text-red-700"}`}>{table.available_seats}</div></div>
      </div>

      <div className="mt-4 flex items-center gap-3">
        <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-200">
          <div className={`h-full rounded-full ${meta.bar}`} style={{ width: `${Math.min(percent, 100)}%` }} />
        </div>
        <div className="w-24 text-right text-xs font-semibold text-slate-600">{percent}% Occupied</div>
      </div>

      <div className="mt-5 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="text-xs font-black text-ink">Seats to book</div>
          <div className="mt-2">
            <Counter
              value={selectedSeats}
              min={partySize}
              max={Math.max(table.available_seats, partySize)}
              disabled={!available}
              onChange={setSeats}
            />
          </div>
        </div>
        <button className="btn-primary !w-auto justify-center px-5" disabled={!available || saving} type="button" onClick={() => submit(slot, table, selectedSeats)}>
          {available ? <><CalendarDays size={16} /> Book Seats</> : "Unavailable"}
        </button>
      </div>
    </div>
  );
}

function SlotRow({ slot, active, onClick }) {
  const blocked = !isSlotBookable(slot);
  const meta = slotMeta(slot);
  return (
    <button type="button" disabled={blocked} className={`flex w-full items-center justify-between gap-3 rounded-md border px-4 py-3 text-left transition ${active ? "border-brand bg-emerald-50" : blocked ? "cursor-not-allowed border-line bg-slate-100 opacity-70" : "border-line bg-white hover:border-brand/40"}`} onClick={onClick}>
      <div className="flex min-w-0 items-center gap-3">
        <Clock3 size={16} className="shrink-0 text-slate-500" />
        <div className="min-w-0">
          <div className="truncate text-sm font-black text-ink">{slotRange(slot)}</div>
          <div className="truncate text-xs font-semibold text-slate-500">Cleaning: {timeLabel(slot.cleaning_start_time)} - {timeLabel(slot.cleaning_end_time)}</div>
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-3">
        <span className={`hidden rounded-full border px-3 py-1 text-xs font-black sm:inline-flex ${meta.pill}`}>{blocked ? "Unavailable" : meta.label}</span>
        <ChevronDown size={17} className={`text-slate-500 transition ${active ? "rotate-180" : ""}`} />
      </div>
    </button>
  );
}

export default function EmployeeCafeteria() {
  const alert = useSweetAlert();
  const [slots, setSlots] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [selected, setSelected] = useState(null);
  const [activeSlotId, setActiveSlotId] = useState("");
  const [viewMode, setViewMode] = useState("grid");
  const [filterMode, setFilterMode] = useState("all");
  const [settings, setSettings] = useState(defaultSettings);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const partySize = 1;
  const selectedSeats = Math.max(Number(selected?.seats || partySize), partySize);

  const load = async () => {
    setError("");
    try {
      const [slotsRes, bookingsRes, settingsRes] = await Promise.all([
        api.get("/employee/cafeteria/slots/", { params: { booking_date: todayIso() } }),
        api.get("/employee/cafeteria/my-bookings/", { params: { page_size: 10 } }),
        api.get("/employee/cafeteria/settings/"),
      ]);
      const nextSlots = slotsRes.data || [];
      setSlots(nextSlots);
      setSettings(normalizeSettings(settingsFromSlot(nextSlots[0]) || settingsRes.data || {}));
      setBookings(resultsOf(bookingsRes));
      setActiveSlotId((current) => current || nextSlots.find((slot) => isSlotBookable(slot))?.slot_id || nextSlots[0]?.slot_id || "");
    } catch (err) {
      setError(err.message || "Could not load cafeteria slots.");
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

  const activeBookings = useMemo(() => bookings.filter((booking) => booking.booking_status === "BOOKED"), [bookings]);
  const activeSlot = slots.find((slot) => slot.slot_id === activeSlotId) || slots[0];
  const visibleSlots = filterMode === "bookings"
    ? slots.filter((slot) => bookings.some((booking) => booking.slot_id === slot.slot_id && booking.booking_status === "BOOKED"))
    : filterMode === "available"
      ? slots.filter((slot) => !slot.is_past && slot.tables.some((table) => canBook(table, slot)))
      : slots;

  const submit = async (slot, table, requestedSeats) => {
    const seats = Math.max(Number(requestedSeats || selectedSeats), partySize);
    if (seats > table.available_seats) {
      alert.error("Not enough seats", `Only ${table.available_seats} seat(s) are available at this table.`);
      return;
    }
    setSaving(true);
    try {
      await api.post("/employee/cafeteria/book/", {
        booking_date: todayIso(),
        slot_id: slot.slot_id,
        table_id: table.table_id,
        seats_reserved: seats,
        participant_ids: [],
      });
      await alert.success("Seats booked", "Your cafeteria seats have been booked successfully.");
      setSelected(null);
      await load();
    } catch (err) {
      alert.error("Booking failed", err.message || "Please try another table or slot.");
      load();
    } finally {
      setSaving(false);
    }
  };

  const cancelBooking = async (booking) => {
    const confirmed = await alert.confirm("Cancel cafeteria booking?", "The seats will become available again.", "Cancel booking");
    if (!confirmed) return;
    try {
      await api.delete(`/employee/cafeteria/book/${booking.id}/`);
      await alert.success("Booking cancelled", "Your cafeteria booking was cancelled.");
      load();
    } catch (err) {
      alert.error("Could not cancel", err.message || "Please try again.");
    }
  };

  const deleteBooking = async (booking) => {
    const confirmed = await alert.confirm("Remove cancelled booking?", "It will disappear from your history only.", "Remove");
    if (!confirmed) return;
    try {
      await api.delete(`/employee/cafeteria/delete/${booking.id}/`);
      await alert.success("Removed", "Cancelled booking removed from your history.");
      load();
    } catch (err) {
      alert.error("Could not remove booking", err.message || "Please try again.");
    }
  };

  return (
    <div className="space-y-5">
      <div className="overflow-hidden rounded-lg border border-emerald-100 bg-gradient-to-r from-sky-50 via-white to-emerald-50 p-5 shadow-sm md:p-6">
        <div className="flex flex-col gap-5 xl:flex-row xl:items-center xl:justify-between">
          <div className="flex items-center gap-4">
            <div className="grid h-16 w-16 place-items-center rounded-xl bg-emerald-500 text-white shadow-lg shadow-emerald-500/20">
              <Utensils size={32} />
            </div>
            <div>
              <div className="text-xs font-black uppercase text-emerald-700">Cafeteria</div>
              <h1 className="mt-1 text-2xl font-black text-ink md:text-4xl">Book your lunch seats</h1>
              <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">Lunch seats open at {timeLabel(settings.booking_unlock_time)} and follow the live cafeteria schedule set by admin.</p>
            </div>
          </div>

          <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
            <div className="grid gap-3 rounded-lg border border-line bg-white/80 p-3 shadow-sm sm:grid-cols-3">
              <InfoItem icon={CalendarDays} label="Lunch Window" value={`${timeLabel(settings.lunch_start_time)} - ${timeLabel(settings.lunch_end_time)}`} />
              <InfoItem icon={Clock3} label="Slot Duration" value={`${settings.slot_duration_minutes} Minutes`} />
              <InfoItem icon={Sparkles} label="Break Time" value={`${settings.break_duration_minutes} Minutes`} />
            </div>
            <button className="btn-secondary !w-auto justify-center" type="button" onClick={load}><RefreshCw size={16} /> Refresh</button>
          </div>
        </div>
      </div>

      {error && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm font-semibold text-accent">{error}</div>}

      <main className="space-y-5">
          <div className="panel overflow-hidden">
            <div className="flex flex-col gap-4 border-b border-line p-4 lg:flex-row lg:items-center lg:justify-between">
              <div className="flex min-w-0 items-center gap-3">
                <CalendarDays size={18} className="shrink-0 text-ink" />
                <div className="truncate text-base font-black text-ink">{shortDate()}</div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <SegmentedButton active={filterMode === "all"} onClick={() => setFilterMode("all")}>All Slots</SegmentedButton>
                <SegmentedButton active={filterMode === "available"} onClick={() => setFilterMode("available")}>Available Only</SegmentedButton>
                <SegmentedButton active={filterMode === "bookings"} onClick={() => setFilterMode("bookings")}>My Bookings</SegmentedButton>
                <div className="ml-auto flex items-center gap-1 rounded-md bg-slate-100 p-1">
                  <button className={`grid h-9 w-9 place-items-center rounded-md ${viewMode === "list" ? "bg-white text-brand shadow-sm" : "text-slate-500"}`} type="button" onClick={() => setViewMode("list")} title="List view"><List size={17} /></button>
                  <button className={`grid h-9 w-9 place-items-center rounded-md ${viewMode === "grid" ? "bg-white text-brand shadow-sm" : "text-slate-500"}`} type="button" onClick={() => setViewMode("grid")} title="Grid view"><Grid2X2 size={17} /></button>
                </div>
              </div>
            </div>

            <div className="border-b border-line p-4">
              {loading ? (
                <div className="text-sm font-semibold text-slate-500">Loading cafeteria slots...</div>
              ) : (
                <div className="flex items-center gap-3 overflow-x-auto pb-1">
                  <ChevronLeft size={18} className="shrink-0 text-slate-400" />
                  {visibleSlots.map((slot) => {
                    const blocked = !isSlotBookable(slot);
                    return (
                    <button key={slot.slot_id} disabled={blocked} className={`min-w-36 rounded-lg border px-4 py-3 text-center transition ${activeSlotId === slot.slot_id ? "border-emerald-500 bg-emerald-50 text-emerald-800" : blocked ? "cursor-not-allowed border-slate-200 bg-slate-100 text-slate-400 opacity-70" : "border-line bg-slate-50 text-ink hover:border-brand/40"}`} type="button" onClick={() => setActiveSlotId(slot.slot_id)}>
                      <div className="text-base font-black">{timeLabel(slot.start_time)}</div>
                      <div className="mt-1 text-xs font-semibold">{timeLabel(slot.end_time)}</div>
                      {blocked && <div className="mt-1 text-[11px] font-black uppercase">Unavailable</div>}
                    </button>
                    );
                  })}
                  <ChevronRight size={18} className="shrink-0 text-slate-400" />
                  {!visibleSlots.length && <div className="rounded-md border border-dashed border-line p-4 text-sm font-semibold text-slate-500">No slots match this view.</div>}
                </div>
              )}
            </div>

            {activeSlot ? (
              <div className="p-4">
                <div className="mb-4 flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
                  <div className="flex items-center gap-3">
                    <Clock3 size={18} className="text-emerald-700" />
                    <h2 className="text-xl font-black text-emerald-700">{slotRange(activeSlot)}</h2>
                    <span className={`rounded-full px-3 py-1 text-xs font-black ${isSlotBookable(activeSlot) ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-700"}`}>{isSlotBookable(activeSlot) ? "Booking Open" : "Unavailable"}</span>
                  </div>
                  <div className="text-sm font-semibold text-slate-600">Cleaning: {timeLabel(activeSlot.cleaning_start_time)} - {timeLabel(activeSlot.cleaning_end_time)}</div>
                </div>

                <div className={viewMode === "grid" ? "grid gap-4 lg:grid-cols-2" : "grid gap-3"}>
                  {activeSlot.tables.map((table) => (
                    <TableCard
                      key={`${activeSlot.slot_id}-${table.table_id}`}
                      table={table}
                      slot={activeSlot}
                      selected={selected}
                      seats={selectedSeats}
                      partySize={partySize}
                      setSelected={setSelected}
                      submit={submit}
                      saving={saving}
                    />
                  ))}
                  {!activeSlot.tables.length && <div className="rounded-md border border-dashed border-line p-4 text-sm font-semibold text-slate-500">No tables configured.</div>}
                </div>

                <div className="mt-5 grid gap-2">
                  {visibleSlots.filter((slot) => slot.slot_id !== activeSlot.slot_id).map((slot) => (
                    <SlotRow key={slot.slot_id} slot={slot} active={false} onClick={() => setActiveSlotId(slot.slot_id)} />
                  ))}
                </div>
              </div>
            ) : (
              !loading && <div className="p-6 text-sm font-semibold text-slate-500">No cafeteria slots are configured.</div>
            )}
          </div>

          <div className="panel overflow-hidden">
            <div className="flex items-center justify-between gap-3 border-b border-line p-4">
              <h2 className="font-black text-ink"><UserRound className="mr-2 inline text-brand" size={18} /> My Bookings</h2>
              <div className="text-xs font-black uppercase text-brand">{activeBookings.length} confirmed</div>
            </div>
            <div className="p-4">
              {bookings.length ? (
                <div className="space-y-3">
                  {bookings.map((booking) => (
                    <div key={booking.id} className="grid gap-3 rounded-lg border border-line bg-white p-4 md:grid-cols-[8rem_1fr_7rem_8rem_8rem_auto] md:items-center">
                      <div>
                        <div className="text-lg font-black text-emerald-700">{timeLabel(booking.start_time)}</div>
                        <div className="text-sm font-semibold text-slate-500">{timeLabel(booking.end_time)}</div>
                      </div>
                      <div>
                        <div className="text-xs font-bold text-slate-500">Table</div>
                        <div className="mt-1 font-black text-ink">{booking.table?.table_name || "-"}</div>
                      </div>
                      <div>
                        <div className="text-xs font-bold text-slate-500">Seats</div>
                        <div className="mt-1 font-black text-ink">{booking.seats_reserved}</div>
                      </div>
                      <div>
                        <div className="text-xs font-bold text-slate-500">Status</div>
                        <div className="mt-1"><StatusBadge value={booking.booking_status} /></div>
                      </div>
                      <div>
                        <div className="text-xs font-bold text-slate-500">Booked at</div>
                        <div className="mt-1 text-sm font-semibold text-slate-600">{booking.booking_date}</div>
                      </div>
                      <div className="flex justify-end gap-2">
                        {booking.can_cancel && <button className="btn-secondary !w-auto" onClick={() => cancelBooking(booking)} type="button">Cancel</button>}
                        {booking.can_delete && <button className="btn-danger !w-auto" onClick={() => deleteBooking(booking)} title="Remove from history" type="button"><Trash2 size={15} /></button>}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="rounded-md border border-dashed border-line p-5 text-sm font-semibold text-slate-500"><Utensils className="mr-2 inline" size={16} /> No cafeteria bookings yet.</div>
              )}
            </div>
          </div>
      </main>
    </div>
  );
}

function InfoItem({ icon: Icon, label, value }) {
  return (
    <div className="flex min-w-0 items-center gap-3 px-2">
      <Icon size={24} className="shrink-0 text-brand" />
      <div className="min-w-0">
        <div className="truncate text-xs font-black text-ink">{label}</div>
        <div className="mt-1 truncate text-xs font-semibold text-slate-600">{value}</div>
      </div>
    </div>
  );
}

function SegmentedButton({ active, onClick, children }) {
  return (
    <button type="button" className={`rounded-md border px-4 py-2 text-sm font-black transition ${active ? "border-emerald-300 bg-emerald-50 text-emerald-700" : "border-line bg-white text-ink hover:border-brand/40"}`} onClick={onClick}>
      {children}
    </button>
  );
}
