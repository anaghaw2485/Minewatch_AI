import { useState } from "react";
import { AlertTriangle, CheckCircle } from "lucide-react";
import { request } from "../api";
import { Card, ErrorNote, PageHeader, SecondaryButton } from "../components/ui";
import { formatDate, isOpen } from "../components/helpers";

export default function Alerts({ data, refresh, canEdit }) {
  const { alerts } = data;
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState("");
  const [showResolved, setShowResolved] = useState(false);
  const shown = showResolved ? alerts : alerts.filter(isOpen);

  const toggle = async alert => {
    setBusy(alert.id);
    setError("");
    try {
      await request(`/alerts/${alert.id}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: isOpen(alert) ? "Resolved" : "Open" }),
      });
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <PageHeader
        title="Alerts"
        description="An alert opens when an image analysis marks 15% or more of the image as changed (30% or more is high)."
        action={
          <label className="flex items-center gap-2 text-sm text-slate-300">
            <input type="checkbox" checked={showResolved} onChange={e => setShowResolved(e.target.checked)}
              className="w-4 h-4 accent-emerald-400" />
            Show resolved
          </label>
        }
      />
      <div className="mb-5"><ErrorNote>{error}</ErrorNote></div>
      <div className="space-y-4">
        {shown.map(alert => {
          const open = isOpen(alert);
          const high = String(alert.severity).toLowerCase() === "high";
          return (
            <Card key={alert.id} className="p-5 sm:p-6 flex flex-col sm:flex-row sm:items-start gap-4">
              <div className={`p-3 rounded-xl self-start ${high ? "bg-red-500/10" : "bg-amber-500/10"}`}>
                <AlertTriangle className={high ? "text-red-400" : "text-amber-400"} />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex gap-3 items-center flex-wrap">
                  <h2 className="font-semibold">{alert.severity} alert · {alert.site_name || "No site"}</h2>
                  <span className={`text-xs px-3 py-1 rounded-full ${open ? "bg-amber-500/10 text-amber-400" : "bg-emerald-500/10 text-emerald-400"}`}>
                    {alert.status}
                  </span>
                </div>
                <p className="text-sm text-slate-400 mt-2">{alert.message}</p>
                <p className="text-xs text-slate-500 mt-2">{formatDate(alert.created_at)}</p>
              </div>
              {canEdit && (
                <SecondaryButton onClick={() => toggle(alert)} disabled={busy === alert.id} className="w-full sm:w-auto">
                  {busy === alert.id ? "Updating..." : open ? "Mark resolved" : "Reopen"}
                </SecondaryButton>
              )}
            </Card>
          );
        })}
      </div>
      {!shown.length && (
        <Card className="p-10 text-center">
          <CheckCircle className="mx-auto text-emerald-400 mb-3" size={36} />
          <p className="font-semibold">{alerts.length ? "No open alerts" : "No alerts yet"}</p>
        </Card>
      )}
    </>
  );
}
