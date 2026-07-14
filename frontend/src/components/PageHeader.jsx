export default function PageHeader({ eyebrow, title, description, actions }) {
  return (
    <div className="page-band mb-5 rounded-lg border border-white/80 p-4 shadow-sm shadow-slate-200/70 md:p-5">
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div className="min-w-0">
          {eyebrow && <div className="text-xs font-bold uppercase text-brand">{eyebrow}</div>}
          <h1 className="mt-1 break-words text-2xl font-bold text-ink md:text-3xl">{title}</h1>
          {description && <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">{description}</p>}
        </div>
        {actions && <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">{actions}</div>}
      </div>
    </div>
  );
}
