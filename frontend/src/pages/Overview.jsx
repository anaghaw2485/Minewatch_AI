import { useNavigate } from "react-router-dom";
import { AlertTriangle, Mountain, RefreshCw, Satellite, ScanLine } from "lucide-react";
import ChangeChart from "../components/ChangeChart";
import { Button, Card, Loading, StatCard } from "../components/ui";

export default function Overview({ data, refresh, canEdit }) {
  const navigate = useNavigate();
  const { stats, analyses, loading } = data;

  return (
    <div className="space-y-7">
      <section className="mining-hero">
        <div className="mining-hero-content">
          <div className="hero-eyebrow"><span className="status-dot" /> SATELLITE MINING MONITORING</div>
          <h1>MineWatch <span>AI</span></h1>
          <p>Watch registered mining sites for changes in land, vegetation and water.</p>
          {canEdit && (
            <Button onClick={() => navigate("/analysis")} className="mt-6">
              <Satellite size={18} /> Start new analysis
            </Button>
          )}
        </div>
      </section>

      <div className="flex justify-between items-center gap-4">
        <h2 className="text-xl font-bold">Overview</h2>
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
            <StatCard title="Image analyses" value={stats.total_analyses ?? 0}
              subtitle="Completed" icon={Satellite} />
            <StatCard title="Average change" value={`${stats.average_change_percentage ?? 0}%`}
              subtitle="Of pixels, across analyses" icon={ScanLine} color="cyan" />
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
