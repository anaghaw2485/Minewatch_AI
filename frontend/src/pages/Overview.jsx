import { useNavigate } from "react-router-dom";
import { AlertTriangle, Loader2, Mountain, PlayCircle, RefreshCw, Satellite } from "lucide-react";
import ChangeChart from "../components/ChangeChart";
import { Button, Card, Loading, SecondaryButton, StatCard } from "../components/ui";

export default function Overview({ data, refresh, canAnalyse, user }) {
  const navigate = useNavigate();
  const { stats, analyses, loading } = data;

  return (
    <div className="space-y-7">
      <section className="mining-hero">
        <div className="mining-hero-content">
          <div className="hero-eyebrow"><span className="status-dot" /> SATELLITE MINING MONITORING</div>
          <h1>MineWatch <span>AI</span></h1>
          <p>
            Compare a before and an after satellite image of a mine: a trained Siamese U-Net marks every area
            that changed, such as new pits, spoil heaps and cleared land.
          </p>
          <div className="flex flex-wrap gap-3 mt-6">
            {canAnalyse && (
              <Button onClick={() => navigate("/analysis")}>
                <Satellite size={18} /> Start new analysis
              </Button>
            )}
            <SecondaryButton onClick={() => navigate("/demo")} className="bg-[#07131b]/70">
              <PlayCircle size={18} /> Try the demo
            </SecondaryButton>
          </div>
        </div>
      </section>

      <div className="flex justify-between items-center gap-4">
        <h2 className="text-xl font-bold">
          {user?.role === "analyst" ? `Welcome, ${user.name || user.username}` : "Overview"}
        </h2>
        <button type="button" onClick={refresh} aria-label="Refresh" title="Refresh"
          className="glass-panel p-3 text-emerald-400">
          <RefreshCw size={18} />
        </button>
      </div>

      {loading ? <Loading>Loading dashboard...</Loading> : (
        <>
          <div className="grid grid-cols-2 xl:grid-cols-4 gap-3 sm:gap-6">
            <StatCard title="Mining sites" value={stats.total_sites ?? 0}
              subtitle="Registered for monitoring" icon={Mountain} />
            <StatCard title={user?.role === "analyst" ? "Your analyses" : "Image analyses"} value={stats.total_analyses ?? 0}
              subtitle={stats.total_analyses ? `Average ${stats.average_change_percentage}% of pixels changed` : "Completed"} icon={Satellite} />
            <StatCard title="In progress" value={stats.pending_analyses ?? 0}
              subtitle="Waiting or running" icon={Loader2} color="cyan" />
            <StatCard title="Open alerts" value={stats.open_alerts ?? 0}
              subtitle="Waiting for review" icon={AlertTriangle} color="amber" />
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
            <div className="xl:col-span-2 min-w-0"><ChangeChart analyses={analyses} /></div>
            <Card className="p-5 sm:p-6">
              <h2 className="font-semibold text-lg mb-5">Recent activity</h2>
              {analyses.length ? (
                <ul className="space-y-5">
                  {analyses.slice(0, 5).map(item => (
                    <li key={item.id} className="flex gap-3">
                      <span className="status-dot mt-2 shrink-0" />
                      <div>
                        <p className="text-sm font-medium">{item.site_name || "Unassigned site"}</p>
                        <p className="text-xs text-emerald-400 mt-1">{item.changed_area_percentage}% changed</p>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : <p className="text-sm text-slate-500">No activity yet.</p>}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
