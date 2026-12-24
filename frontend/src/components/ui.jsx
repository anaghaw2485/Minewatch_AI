import { AlertTriangle } from "lucide-react";

export function Button({ children, onClick, type = "button", disabled = false, className = "" }) {
  return (
    <button type={type} onClick={onClick} disabled={disabled}
      className={`btn-primary disabled:opacity-50 disabled:pointer-events-none ${className}`}>
      {children}
    </button>
  );
}

export function SecondaryButton({ children, onClick, disabled = false, tone = "green", className = "" }) {
  const tones = {
    green: "text-emerald-400 border-emerald-500/30 hover:bg-emerald-500/10",
    red: "text-red-400 border-red-500/30 hover:bg-red-500/10",
  };
  return (
    <button type="button" onClick={onClick} disabled={disabled}
      className={`inline-flex items-center justify-center gap-2 border rounded-xl px-4 py-2.5 text-sm disabled:opacity-50 ${tones[tone]} ${className}`}>
      {children}
    </button>
  );
}

export function Card({ children, className = "" }) {
  return <div className={`glass-card ${className}`}>{children}</div>;
}

// Full class names, so Tailwind includes them in the build.
const statColors = {
  emerald: ["bg-emerald-500/10", "text-emerald-400"],
  cyan: ["bg-cyan-500/10", "text-cyan-400"],
  amber: ["bg-amber-500/10", "text-amber-400"],
};

export function StatCard({ title, value, subtitle, icon: Icon, color = "emerald" }) {
  const [background, text] = statColors[color];
  return (
    <Card className="p-4 sm:p-6">
      <div className="flex justify-between items-start gap-3">
        <div className="min-w-0">
          <p className="text-sm text-slate-400">{title}</p>
          <p className="text-2xl sm:text-3xl font-bold mt-3 break-words">{value}</p>
          <p className="text-xs text-slate-500 mt-2">{subtitle}</p>
        </div>
        <div className={`hidden sm:block p-3 rounded-xl shrink-0 ${background}`}>
          <Icon size={22} className={text} />
        </div>
      </div>
    </Card>
  );
}

export function PageHeader({ title, description, action }) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-7">
      <div>
        <h1 className="text-2xl sm:text-3xl font-bold tracking-tight">{title}</h1>
        {description && <p className="text-sm text-slate-400 mt-2 max-w-2xl">{description}</p>}
      </div>
      {action}
    </div>
  );
}

export function Field({ label, htmlFor, children, hint }) {
  return (
    <div>
      <label htmlFor={htmlFor} className="block text-sm text-slate-400 mb-2">{label}</label>
      {children}
      {hint && <p className="text-xs text-slate-500 mt-2">{hint}</p>}
    </div>
  );
}

export function ErrorNote({ children }) {
  if (!children) return null;
  return (
    <div role="alert" className="flex gap-3 p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-sm text-red-300">
      <AlertTriangle size={18} className="shrink-0 mt-0.5" />
      <span>{children}</span>
    </div>
  );
}

export function Empty({ children }) {
  return <p className="text-center text-sm text-slate-500 py-10">{children}</p>;
}

export function Loading({ children = "Loading..." }) {
  return <p className="py-16 text-center text-sm text-emerald-400">{children}</p>;
}
