import { getUser } from "../../utils/auth.js";
import { useEffect, useRef, useState } from "react";
import { Briefcase, Building2, Check, Mail, Pencil, Phone, ShieldCheck, Trash2, UploadCloud, UserRound, X } from "lucide-react";
import api from "../../api/client.js";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

export default function Profile() {
  const cachedUser = getUser();
  const alert = useSweetAlert();
  const inputRef = useRef(null);
  const [profile, setProfile] = useState({ full_name: cachedUser?.full_name, email: cachedUser?.email, mobile: cachedUser?.mobile, role: cachedUser?.role });
  const [busy, setBusy] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const [crop, setCrop] = useState({ src: "", fileName: "", zoom: 1, x: 0, y: 0 });
  const user = { ...cachedUser, ...profile };
  const initials = String(user?.full_name || user?.email || "E")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");

  useEffect(() => {
    api.get("/employee/profile/")
      .then((res) => setProfile(res.data || {}))
      .catch(() => {});
  }, []);

  useEffect(() => () => {
    if (crop.src) URL.revokeObjectURL(crop.src);
  }, [crop.src]);

  function closeEditor() {
    if (crop.src) URL.revokeObjectURL(crop.src);
    setCrop({ src: "", fileName: "", zoom: 1, x: 0, y: 0 });
    setEditOpen(false);
  }

  function selectPicture(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      alert.error("Unsupported file", "Upload a JPG, PNG, or WebP image.");
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      alert.error("File too large", "Profile photo must be 5 MB or smaller.");
      return;
    }
    if (crop.src) URL.revokeObjectURL(crop.src);
    setCrop({ src: URL.createObjectURL(file), fileName: file.name, zoom: 1, x: 0, y: 0 });
  }

  async function uploadFile(file) {
    const data = new FormData();
    data.append("profile_picture", file);
    setBusy(true);
    try {
      const response = await api.patch("/employee/profile/picture/", data);
      setProfile(response.data || {});
      closeEditor();
      await alert.success("Profile photo updated", "Your new photo is visible on your profile.");
    } catch (error) {
      alert.error("Upload failed", error.message || "Could not update profile photo.");
    } finally {
      setBusy(false);
    }
  }

  async function cropAndUpload() {
    if (!crop.src) return;
    setBusy(true);
    try {
      const image = await loadImage(crop.src);
      const cropSize = 280;
      const outputSize = 512;
      const canvas = document.createElement("canvas");
      canvas.width = outputSize;
      canvas.height = outputSize;
      const context = canvas.getContext("2d");
      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, outputSize, outputSize);
      const scale = Math.min(outputSize / image.width, outputSize / image.height) * crop.zoom;
      const drawWidth = image.width * scale;
      const drawHeight = image.height * scale;
      const moveScale = outputSize / cropSize;
      const dx = (outputSize - drawWidth) / 2 + crop.x * moveScale;
      const dy = (outputSize - drawHeight) / 2 + crop.y * moveScale;
      context.drawImage(image, dx, dy, drawWidth, drawHeight);
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
      if (!blob) throw new Error("Could not crop this image.");
      await uploadFile(new File([blob], crop.fileName || "profile-photo.jpg", { type: "image/jpeg" }));
    } catch (error) {
      setBusy(false);
      alert.error("Crop failed", error.message || "Could not crop this image.");
    }
  }

  async function deletePicture() {
    const confirmed = await alert.confirm("Delete profile photo?", "Your current photo will be removed permanently.", "Delete Photo");
    if (!confirmed) return;
    setBusy(true);
    try {
      const response = await api.delete("/employee/profile/picture/");
      setProfile(response.data || {});
      closeEditor();
      await alert.success("Profile photo deleted", "Your profile photo was removed.");
    } catch (error) {
      alert.error("Delete failed", error.message || "Could not delete profile photo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="employee-hero overflow-hidden rounded-lg border border-white/80 p-5 shadow-sm md:p-6">
        <div className="flex flex-col gap-5 md:flex-row md:items-center md:justify-between">
          <div className="flex items-center gap-4">
            <div className="relative h-20 w-20 shrink-0">
              {user?.profile_picture_url ? (
                <img className="h-20 w-20 rounded-xl object-cover shadow-lg shadow-emerald-900/15" src={user.profile_picture_url} alt={user?.full_name || "Profile"} />
              ) : (
                <div className="grid h-20 w-20 place-items-center rounded-xl bg-emerald-600 text-xl font-black text-white shadow-lg shadow-emerald-900/15">
                  {initials || <UserRound size={28} />}
                </div>
              )}
              <input ref={inputRef} className="hidden" type="file" accept="image/jpeg,image/png,image/webp" onChange={selectPicture} />
            </div>
            <div className="min-w-0">
              <div className="text-xs font-bold uppercase text-brand">Profile</div>
              <h1 className="mt-2 truncate text-2xl font-black text-ink md:text-4xl">{user?.full_name || "Employee"}</h1>
              <div className="mt-3 grid max-w-3xl gap-1.5 text-sm font-semibold text-slate-600">
                <ProfileFact icon={Mail} value={user?.email || "-"} />
                <ProfileFact icon={Phone} value={user?.mobile || "-"} />
                <ProfileFact icon={Briefcase} value={user?.designation || "-"} />
                <ProfileFact icon={Building2} value={user?.department || "-"} />
              </div>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="rounded-md border border-blue-200 bg-blue-50 px-4 py-3 text-sm font-black text-blue-800">
              <ShieldCheck className="mr-2 inline" size={16} /> {String(user?.role || "Employee").replace("_", " ")}
            </div>
            <button type="button" className="btn-secondary !w-auto" onClick={() => setEditOpen(true)}><Pencil size={16} /> Edit Profile</button>
          </div>
        </div>
      </div>

      {editOpen && (
        <div className="modal-backdrop bg-ink/60">
          <div className="modal-card max-w-md">
            <div className="flex items-start justify-between gap-3 border-b border-line p-4">
              <div>
                <div className="text-xs font-bold uppercase text-brand">Edit Profile</div>
                <h2 className="mt-1 text-xl font-black text-ink">Profile Photo</h2>
              </div>
              <button type="button" className="btn-secondary !w-auto" onClick={closeEditor}><X size={18} /></button>
            </div>
            <div className="p-4">
              {crop.src ? (
                <div>
                  <div className="mx-auto h-[280px] w-[280px] overflow-hidden rounded-xl border-4 border-white bg-slate-100 shadow-inner ring-1 ring-line">
                    <img
                      className="h-full w-full object-contain"
                      src={crop.src}
                      alt="Crop preview"
                      style={{ transform: `translate(${crop.x}px, ${crop.y}px) scale(${crop.zoom})` }}
                    />
                  </div>
                  <div className="mt-4 grid gap-3">
                    <RangeControl label="Zoom" min="1" max="3" step="0.05" value={crop.zoom} onChange={(value) => setCrop((current) => ({ ...current, zoom: Number(value) }))} />
                    <RangeControl label="Move horizontal" min="-120" max="120" step="1" value={crop.x} onChange={(value) => setCrop((current) => ({ ...current, x: Number(value) }))} />
                    <RangeControl label="Move vertical" min="-120" max="120" step="1" value={crop.y} onChange={(value) => setCrop((current) => ({ ...current, y: Number(value) }))} />
                  </div>
                  <div className="mt-4 grid gap-2 sm:grid-cols-2">
                    <button type="button" className="btn-primary" onClick={cropAndUpload} disabled={busy}><Check size={16} /> {busy ? "Uploading..." : "Save Photo"}</button>
                    <button type="button" className="btn-secondary" onClick={() => inputRef.current?.click()} disabled={busy}><UploadCloud size={16} /> Choose Other</button>
                  </div>
                </div>
              ) : (
                <>
                  <div className="flex items-center gap-4 rounded-md border border-line bg-slate-50 p-4">
                    {user?.profile_picture_url ? (
                      <img className="h-16 w-16 rounded-xl object-cover" src={user.profile_picture_url} alt={user?.full_name || "Profile"} />
                    ) : (
                      <div className="grid h-16 w-16 place-items-center rounded-xl bg-emerald-600 text-lg font-black text-white">
                        {initials || <UserRound size={24} />}
                      </div>
                    )}
                    <div className="min-w-0">
                      <div className="truncate text-sm font-black text-ink">{user?.full_name || "Employee"}</div>
                      <div className="mt-1 text-xs font-semibold text-slate-500">JPG, PNG, or WebP up to 5 MB.</div>
                    </div>
                  </div>
                  <div className="mt-4 grid gap-2">
                    <button type="button" className="btn-primary" onClick={() => inputRef.current?.click()} disabled={busy}><UploadCloud size={16} /> {user?.profile_picture_url ? "Update Photo" : "Upload Photo"}</button>
                    {user?.profile_picture_url && <button type="button" className="btn-danger" onClick={deletePicture} disabled={busy}><Trash2 size={16} /> Delete Photo</button>}
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function loadImage(src) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("Could not load selected image."));
    image.src = src;
  });
}

function RangeControl({ label, value, onChange, min, max, step }) {
  return (
    <label className="block text-sm font-semibold text-slate-600">
      <span className="mb-1 flex items-center justify-between gap-3">
        <span>{label}</span>
        <span className="text-xs font-black text-slate-400">{Number(value).toFixed(step === "1" ? 0 : 2)}</span>
      </span>
      <input className="w-full accent-emerald-600" type="range" min={min} max={max} step={step} value={value} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function ProfileFact({ icon: Icon, value }) {
  return (
    <span className="inline-flex max-w-full items-center gap-1.5 text-slate-700">
      <Icon className="shrink-0 text-brand" size={15} />
      <span className="truncate">{value}</span>
    </span>
  );
}
