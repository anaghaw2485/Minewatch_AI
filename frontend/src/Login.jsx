import { useState } from "react";
import { Loader2, LogIn, Mountain } from "lucide-react";
import { login } from "./api";

const inputStyle = "w-full mt-2 mb-5 bg-[#0b1720] border border-slate-700 rounded-lg p-3";

export default function Login({ onLogin }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async e => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      onLogin(await login(username, password));
    } catch (err) {
      setError(err.status ? err.message : "Cannot reach the server. If it was asleep, it can take a minute to wake up. Please try again.");
      setBusy(false);
    }
  };

  return (
    <main className="min-h-screen flex items-center justify-center p-5">
      <form onSubmit={submit} className="glass-card w-full max-w-sm p-8">
        <Mountain className="text-emerald-400 mb-4" size={34} />
        <h1 className="text-2xl font-bold">
          MineWatch <span className="text-emerald-400">AI</span>
        </h1>
        <p className="text-sm text-slate-400 mt-2 mb-7">Log in to view your mining sites.</p>

        <label htmlFor="username" className="text-sm text-slate-400">Username</label>
        <input id="username" required autoFocus maxLength={100} autoComplete="username"
          autoCapitalize="none" value={username}
          onChange={e => setUsername(e.target.value)} className={inputStyle} />

        <label htmlFor="password" className="text-sm text-slate-400">Password</label>
        <input id="password" required type="password" maxLength={200} autoComplete="current-password"
          value={password} onChange={e => setPassword(e.target.value)} className={inputStyle} />

        {error && <p role="alert" className="text-sm text-red-400 mb-5">{error}</p>}

        <button type="submit" disabled={busy}
          className="btn-primary w-full flex items-center justify-center gap-2 disabled:opacity-50">
          {busy ? <Loader2 size={18} className="animate-spin" /> : <LogIn size={18} />}
          {busy ? "Logging in..." : "Log in"}
        </button>
      </form>
    </main>
  );
}
