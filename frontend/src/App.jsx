import { useEffect, useState } from "react";
import { getToken, request, setLoggedOutHandler } from "./api";
import Shell from "./components/Shell";
import Login from "./Login";

// Shows the login page until the server confirms who is logged in.
export default function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(() => Boolean(getToken()));
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    setLoggedOutHandler(() => setUser(null));
    if (!checking) return;

    let timer;
    let active = true;
    const check = async () => {
      try {
        const current = await request("/auth/me");
        if (active) setUser(current);
      } catch (err) {
        // Keep the saved login while the server is unreachable or restarting.
        if (active && err.status !== 401) {
          setOffline(true);
          timer = setTimeout(check, 5000);
          return;
        }
      }
      if (active) setChecking(false);
    };
    check();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [checking]);

  if (checking) {
    return (
      <p className="min-h-screen flex items-center justify-center p-5 text-center text-slate-400">
        {offline
          ? "Cannot reach the server. If it was asleep, it can take a minute to wake up. Trying again..."
          : "Loading..."}
      </p>
    );
  }
  return user ? <Shell user={user} /> : <Login onLogin={setUser} />;
}
