import { Building2, UserRound } from "lucide-react";
import { Link } from "react-router-dom";

export default function LoginChoice() {
  return (
    <main className="grid min-h-screen place-items-center bg-slate-50 p-4">
      <section className="w-full max-w-xl rounded-lg border border-line bg-white p-6 shadow-2xl shadow-slate-950/10">
        <div className="text-center">
          <div className="text-xs font-black uppercase text-brand">MyHub</div>
          <h1 className="mt-2 text-2xl font-black text-ink">Choose login</h1>
        </div>
        <div className="mt-6 grid gap-3 sm:grid-cols-2">
          <Link className="rounded-lg border border-line p-5 text-center transition hover:border-brand/40 hover:bg-emerald-50/40" to="/employee/login">
            <UserRound className="mx-auto text-brand" size={30} />
            <div className="mt-3 font-black text-ink">Employee Login</div>
          </Link>
          <Link className="rounded-lg border border-line p-5 text-center transition hover:border-brand/40 hover:bg-emerald-50/40" to="/admin/login">
            <Building2 className="mx-auto text-brand" size={30} />
            <div className="mt-3 font-black text-ink">Admin Login</div>
          </Link>
        </div>
      </section>
    </main>
  );
}
