import { useState } from "react";
import { Download, FileText, Loader2, Mountain, Search } from "lucide-react";
import { requestFile } from "../api";
import { Card, Empty, ErrorNote, PageHeader, StatCard } from "../components/ui";
import { formatDate } from "../components/helpers";

export default function Reports({ data }) {
  const { analyses } = data;
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");

  const download = async id => {
    setBusy(id);
    setError("");
    try {
      const url = URL.createObjectURL(await requestFile(`/reports/analysis/${id}`));
      const link = document.createElement("a");
      link.href = url;
      link.download = `MineWatch_Report_${id}.pdf`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  };

  const shown = analyses.filter(a =>
    `${a.site_name} ${a.site_code} ${a.id}`.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <>
      <PageHeader title="Reports" description="Download a PDF report for any image analysis." />
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 sm:gap-6 mb-6">
        <StatCard title="Reports available" value={analyses.length} subtitle="One per analysis" icon={FileText} />
        <StatCard title="Sites covered" value={new Set(analyses.map(a => a.site_id).filter(Boolean)).size} subtitle="With at least one analysis" icon={Mountain} />
      </div>
      <div className="mb-5"><ErrorNote>{error}</ErrorNote></div>
      <Card className="p-2 sm:p-4">
        <div className="flex gap-3 items-center px-3 border-b border-slate-700/70">
          <Search size={18} className="text-slate-400 shrink-0" />
          <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search by site or number"
            aria-label="Search reports" className="bg-transparent outline-none w-full py-3 text-sm" />
        </div>
        {shown.length ? (
          <div className="table-wrap">
            <table>
              <thead><tr><th>#</th><th>Site</th><th>Changed</th><th>Date</th><th><span className="sr-only">Report</span></th></tr></thead>
              <tbody>
                {shown.map(item => (
                  <tr key={item.id}>
                    <td className="text-emerald-400">{item.id}</td>
                    <td>{item.site_name || "No site"}</td>
                    <td>{item.changed_area_percentage}%</td>
                    <td>{formatDate(item.created_at)}</td>
                    <td>
                      <button type="button" onClick={() => download(item.id)} disabled={busy === item.id}
                        className="text-emerald-400 inline-flex gap-2 items-center whitespace-nowrap">
                        {busy === item.id ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />}
                        PDF
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <Empty>{analyses.length ? "No reports match your search." : "No reports yet."}</Empty>}
      </Card>
    </>
  );
}
