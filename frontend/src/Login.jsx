import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Eye, EyeOff, Loader2, LogIn, Mountain, PlayCircle, UserPlus } from "lucide-react";
import { login, signup, wakeServer } from "./api";

const inputStyle = "w-full mt-2 bg-[#0b1720] border border-slate-700 rounded-lg p-3 focus:border-emerald-500 outline-none";
const SLEEPING = "The server is waking up. On free hosting this takes up to a minute after a quiet spell. Please try again in a moment.";

function Input({ id, label, hint, ...props }) {
  return (
    <div className="mb-4">
      <label htmlFor={id} className="text-sm text-slate-400">{label}</label>
      <input id={id} name={id} required className={inputStyle} {...props} />
      {hint && <p className="text-xs text-slate-500 mt-1">{hint}</p>}
    </div>
  );
}

function PasswordInput({ id, label, hint, ...props }) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="mb-4">
      <label htmlFor={id} className="text-sm text-slate-400">{label}</label>
      <div className="relative">
        <input id={id} name={id} required type={visible ? "text" : "password"} maxLength={200}
          className={`${inputStyle} pr-12`} {...props} />
        <button type="button" onClick={() => setVisible(!visible)}
          aria-label={visible ? "Hide password" : "Show password"}
          className="absolute right-3 top-1/2 translate-y-[-30%] text-slate-400 hover:text-slate-200">
          {visible ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      </div>
      {hint && <p className="text-xs text-slate-500 mt-1">{hint}</p>}
    </div>
  );
}

export default function Login({ onLogin }) {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({ name: "", email: "", username: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [server, setServer] = useState("checking");

  // Wake the server while the person types.
  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => active && setServer(current => current === "checking" ? "waking" : current), 1500);
    wakeServer().then(({ awake }) => active && setServer(awake ? "ready" : "unreachable"));
    return () => { active = false; clearTimeout(timer); };
  }, []);

  const change = e => setForm({ ...form, [e.target.name]: e.target.value });
  const switchMode = next => { setMode(next); setError(""); };

  const submit = async e => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      onLogin(mode === "login" ? await login(form.username, form.password) : await signup(form));
    } catch (err) {
      setError(err.status ? err.message : SLEEPING);
      setBusy(false);
    }
  };

  const signingUp = mode === "signup";
  return (
    <main className="min-h-screen flex items-center justify-center p-5">
      <div className="w-full max-w-sm">
        <form onSubmit={submit} className="glass-card p-8">
          <Mountain className="text-emerald-400 mb-4" size={34} />
          <h1 className="text-2xl font-bold">
            MineWatch <span className="text-emerald-400">AI</span>
          </h1>
          <p className="text-sm text-slate-400 mt-2 mb-6">
            {signingUp
              ? "Create an account to analyse your own satellite images."
              : "AI change detection for mining sites from satellite images."}
          </p>

          <div role="tablist" className="grid grid-cols-2 gap-1 p-1 mb-6 rounded-lg bg-[#0b1720] border border-slate-800">
            {[["login", "Log in"], ["signup", "Sign up"]].map(([key, label]) => (
              <button key={key} type="button" role="tab" aria-selected={mode === key} onClick={() => switchMode(key)}
                className={`py-2 rounded-md text-sm ${mode === key ? "bg-emerald-500/15 text-emerald-300" : "text-slate-400"}`}>
                {label}
              </button>
            ))}
          </div>

          {signingUp && (
            <>
              <Input id="name" label="Full name" maxLength={100} autoComplete="name" value={form.name} onChange={change} />
              <Input id="email" label="Email" type="email" maxLength={254} autoComplete="email" value={form.email} onChange={change} />
            </>
          )}
          <Input id="username" label={signingUp ? "Username" : "Username or email"} autoFocus
            maxLength={signingUp ? 40 : 254} autoComplete="username" autoCapitalize="none" spellCheck={false}
            pattern={signingUp ? "[A-Za-z0-9_.\\-]{3,40}" : undefined}
            hint={signingUp ? "3 to 40 letters, numbers, dots, dashes or underscores." : undefined}
            value={form.username} onChange={change} />
          <PasswordInput id="password" label="Password" minLength={signingUp ? 10 : undefined}
            autoComplete={signingUp ? "new-password" : "current-password"}
            hint={signingUp ? "At least 10 characters." : undefined}
            value={form.password} onChange={change} />

          {error && <p role="alert" className="text-sm text-red-400 mb-4">{error}</p>}

          <button type="submit" disabled={busy}
            className="btn-primary w-full flex items-center justify-center gap-2 disabled:opacity-50 mt-2">
            {busy ? <Loader2 size={18} className="animate-spin" /> : signingUp ? <UserPlus size={18} /> : <LogIn size={18} />}
            {busy ? (signingUp ? "Creating account..." : "Logging in...") : signingUp ? "Create account" : "Log in"}
          </button>

          <p role="status" className="text-xs mt-4 flex items-center gap-2 text-slate-500">
            <span className={`status-dot ${server === "ready" ? "" : "offline"}`} />
            {server === "ready" && "Server ready"}
            {server === "checking" && "Connecting to the server..."}
            {server === "waking" && "Waking the server (free hosting, up to a minute)..."}
            {server === "unreachable" && "Server not reachable yet. You can still try the demo."}
          </p>
        </form>

        <Link to="/demo" className="glass-card mt-4 p-4 flex items-center gap-3 hover:border-emerald-500/40">
          <PlayCircle className="text-emerald-400 shrink-0" size={26} />
          <span>
            <span className="block font-semibold text-sm">Try the demo, no account needed</span>
            <span className="block text-xs text-slate-400">Real model results on sample mining images, ready instantly.</span>
          </span>
        </Link>
      </div>
    </main>
  );
}
