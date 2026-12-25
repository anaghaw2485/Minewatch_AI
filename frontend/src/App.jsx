import { Suspense, lazy, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Mountain } from "lucide-react";
import { getToken, request, setLoggedOutHandler } from "./api";
import Shell from "./components/Shell";
import { Loading } from "./components/ui";
import Login from "./Login";

const Demo = lazy(() => import("./pages/Demo"));

// The demo needs no account and no server: its results are files on the site.
function PublicDemo() {
  return (
    <div className="min-h-screen">
      <header className="app-topbar sticky top-0 z-30 flex items-center gap-3 px-4 sm:px-8 h-16">
        <Mountain className="text-emerald-400" size={22} />
        <p className="font-bold flex-1">MineWatch <span className="text-emerald-400">AI</span> <span className="text-slate-400 font-normal">· Demo</span></p>
        <Link to="/" className="btn-primary text-sm px-4 py-2">Log in or sign up</Link>
      </header>
      <main className="page-content">
        <Suspense fallback={<Loading />}><Demo /></Suspense>
      </main>
    </div>
  );
}

// Shows the login page until the server confirms who is logged in.
export default function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(() => Boolean(getToken()));
  const [offline, setOffline] = useState(false);
  const { pathname } = useLocation();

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

  if (!user && pathname.startsWith("/demo")) return <PublicDemo />;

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
