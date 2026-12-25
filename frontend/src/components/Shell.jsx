import { Suspense, lazy, useCallback, useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import {
  Activity, AlertTriangle, BarChart3, Bell, FileText, Globe, History as HistoryIcon,
  LayoutDashboard, LogOut, Menu, Mountain, PlayCircle, Satellite, X,
} from "lucide-react";
import { logout, request } from "../api";
import { isOpen } from "./helpers";
import { Loading } from "./ui";

// Each page is downloaded the first time it is opened.
const pages = {
  Overview: lazy(() => import("../pages/Overview")),
  Demo: lazy(() => import("../pages/Demo")),
  SatelliteAnalysis: lazy(() => import("../pages/SatelliteAnalysis")),
  MiningSites: lazy(() => import("../pages/MiningSites")),
  MiningMap: lazy(() => import("../pages/MiningMap")),
  History: lazy(() => import("../pages/History")),
  EnvironmentalMonitoring: lazy(() => import("../pages/EnvironmentalMonitoring")),
  Alerts: lazy(() => import("../pages/Alerts")),
  Analytics: lazy(() => import("../pages/Analytics")),
  Reports: lazy(() => import("../pages/Reports")),
};

const NAVIGATION = [
  { path: "/", name: "Overview", icon: LayoutDashboard, page: "Overview" },
  { path: "/demo", name: "Try Demo", icon: PlayCircle, page: "Demo" },
  { path: "/analysis", name: "Satellite Analysis", icon: Satellite, page: "SatelliteAnalysis", runsAnalyses: true },
  { path: "/sites", name: "Mining Sites", icon: Mountain, page: "MiningSites" },
  { path: "/map", name: "Map", icon: Globe, page: "MiningMap" },
  { path: "/history", name: "Analysis History", icon: HistoryIcon, page: "History" },
  { path: "/environment", name: "Environmental Monitoring", icon: Activity, page: "EnvironmentalMonitoring" },
  { path: "/alerts", name: "Alerts", icon: AlertTriangle, page: "Alerts" },
  { path: "/analytics", name: "Analytics", icon: BarChart3, page: "Analytics" },
  { path: "/reports", name: "Reports", icon: FileText, page: "Reports" },
];

const EMPTY = { stats: {}, sites: [], analyses: [], alerts: [], loading: true, online: false };

function useDashboardData() {
  const [data, setData] = useState(EMPTY);

  const load = useCallback(async () => {
    try {
      const [stats, analyses, alerts, sites] = await Promise.all(
        ["/dashboard/stats", "/analyses", "/alerts", "/sites"].map(url => request(url))
      );
      setData({ stats, analyses, alerts, sites, loading: false, online: true });
    } catch (err) {
      console.error("Refresh failed:", err);
      setData(previous => ({ ...previous, loading: false, online: false }));
    }
  }, []);

  useEffect(() => {
    const first = setTimeout(load, 0);
    const timer = setInterval(load, 30000);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [load]);

  return [data, load];
}

function Notifications({ alerts }) {
  const [open, setOpen] = useState(false);
  const openAlerts = alerts.filter(isOpen);
  return (
    <div className="relative">
      <button type="button" onClick={() => setOpen(!open)} aria-label={`Alerts: ${openAlerts.length} open`}
        aria-expanded={open} className="relative glass-panel p-2.5">
        <Bell size={19} className="text-slate-300" />
        {openAlerts.length > 0 && (
          <span className="absolute -top-1 -right-1 min-w-4 h-4 px-1 rounded-full bg-red-500 text-[10px] leading-4 text-center">
            {openAlerts.length}
          </span>
        )}
      </button>
      {open && (
        <>
          <button type="button" aria-label="Close" className="fixed inset-0 z-40 cursor-default" onClick={() => setOpen(false)} />
          <div className="absolute right-0 top-12 w-72 max-w-[calc(100vw-2rem)] glass-panel p-4 z-50">
            <p className="font-semibold mb-2">Open alerts</p>
            {openAlerts.slice(0, 5).map(a => (
              <NavLink key={a.id} to="/alerts" onClick={() => setOpen(false)} className="block py-3 border-t border-slate-700">
                <span className="block text-sm">{a.severity} alert</span>
                <span className="block text-xs text-slate-400 mt-1">{a.site_name || "No site"}</span>
              </NavLink>
            ))}
            {!openAlerts.length && <p className="text-xs text-slate-500">Nothing to review.</p>}
          </div>
        </>
      )}
    </div>
  );
}

export default function Shell({ user }) {
  const canEdit = user.role === "admin";
  const canAnalyse = canEdit || user.role === "analyst";
  const [data, refresh] = useDashboardData();
  const [menuOpen, setMenuOpen] = useState(false);
  const { pathname } = useLocation();
  const items = NAVIGATION.filter(item => canAnalyse || !item.runsAnalyses);
  const current = items.find(item => item.path === pathname) || items[0];
  const openCount = data.alerts.filter(isOpen).length;

  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  useEffect(() => { document.title = `${current.name} · MineWatch AI`; }, [current]);

  return (
    <div className="min-h-screen lg:flex">
      {menuOpen && <button type="button" aria-label="Close menu" className="fixed inset-0 bg-black/60 z-40 lg:hidden" onClick={() => setMenuOpen(false)} />}

      <aside className={`app-sidebar fixed lg:sticky top-0 left-0 z-50 h-dvh w-72 shrink-0 flex flex-col transition-transform duration-300
        ${menuOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}`}>
        <div className="flex items-center justify-between gap-3 px-6 py-6 border-b border-slate-800/70">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center">
              <Mountain className="text-emerald-400" size={22} />
            </div>
            <div>
              <p className="text-lg font-bold tracking-tight">MineWatch <span className="text-emerald-400">AI</span></p>
              <p className="text-[10px] text-slate-500 tracking-[2px]">MINING INTELLIGENCE</p>
            </div>
          </div>
          <button type="button" onClick={() => setMenuOpen(false)} aria-label="Close menu" className="lg:hidden p-1 text-slate-400"><X /></button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {items.map(({ path, name, icon: Icon }) => (
            <NavLink key={path} to={path} end onClick={() => setMenuOpen(false)}
              className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <Icon size={19} className="shrink-0" />
              <span className="flex-1">{name}</span>
              {path === "/alerts" && openCount > 0 && (
                <span className="text-[10px] bg-red-500/15 text-red-400 px-2 py-0.5 rounded-full">{openCount}</span>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="p-4 border-t border-slate-800/70 flex items-center gap-3">
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium truncate">{user.name || user.username}</p>
            <p className="text-xs text-slate-500 truncate">
              {canEdit ? "Administrator" : canAnalyse ? "Analyst · sees own analyses" : "View only"}
            </p>
          </div>
          <button type="button" onClick={logout} aria-label="Log out" title="Log out" className="glass-panel p-2.5">
            <LogOut size={18} className="text-slate-300" />
          </button>
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col min-h-screen">
        <header className="app-topbar sticky top-0 z-30 flex items-center gap-3 px-4 sm:px-8 h-16">
          <button type="button" onClick={() => setMenuOpen(true)} aria-label="Open menu" className="lg:hidden p-1 -ml-1 text-slate-300">
            <Menu size={24} />
          </button>
          <p className="font-semibold truncate flex-1">{current.name}</p>
          <span className="hidden sm:flex items-center gap-2 text-xs text-slate-400">
            <span className={`status-dot ${data.online ? "" : "offline"}`} />
            {data.online ? "Connected" : data.loading ? "Connecting..." : "Server unreachable"}
          </span>
          <Notifications alerts={data.alerts} />
        </header>

        {!data.online && !data.loading && (
          <p role="status" className="bg-amber-500/10 text-amber-300 text-sm px-4 sm:px-8 py-2">
            Cannot reach the server. Showing the last data loaded; retrying every 30 seconds.
          </p>
        )}

        <main className="page-content flex-1 fade-in" key={pathname}>
          <Suspense fallback={<Loading />}>
            <Routes>
              {items.map(({ path, page }) => {
                const Page = pages[page];
                return <Route key={path} path={path} element={<Page data={data} refresh={refresh} canEdit={canEdit} canAnalyse={canAnalyse} user={user} />} />;
              })}
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </main>

        <footer className="px-4 sm:px-8 py-5 border-t border-slate-800/60 text-xs text-slate-500 flex flex-wrap justify-between gap-2">
          <span>© 2026 MineWatch AI</span>
          <span>Satellite data: Copernicus Sentinel-2 · Maps: OpenStreetMap</span>
        </footer>
      </div>
    </div>
  );
}
