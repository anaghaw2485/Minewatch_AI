import { useSearchParams } from "react-router-dom";
import { Card, Empty, PageHeader } from "../components/ui";
import { formatDate, inputClass } from "../components/helpers";
import SiteOptions from "../components/SiteOptions";

export default function History({ data, canAnalyse, user }) {
  const { analyses, sites } = data;
  const [params, setParams] = useSearchParams();
  const site = params.get("site") || "";
  const shown = site ? analyses.filter(item => String(item.site_id) === site) : analyses;
  const ownOnly = user?.role === "analyst";

  return (
    <>
      <PageHeader
        title="Analysis history"
        description={ownOnly ? "Your before-and-after image analyses." : "Every before-and-after image analysis."}
        action={
          <select aria-label="Site" value={site} onChange={e => setParams(e.target.value ? { site: e.target.value } : {})}
            className={`${inputClass} sm:w-72`}>
            <option value="">All sites</option>
            <SiteOptions sites={sites} />
          </select>
        }
      />
      <Card className="p-2 sm:p-4">
        {shown.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>#</th><th>Site</th><th>Changed</th><th>Image size</th>
                  {!ownOnly && <th>Run by</th>}<th>Date</th>
                </tr>
              </thead>
              <tbody>
                {shown.map(item => (
                  <tr key={item.id}>
                    <td className="text-slate-500">{item.id}</td>
                    <td>{item.site_name || "No site"}</td>
                    <td className="text-emerald-400">{item.changed_area_percentage}%</td>
                    <td>{item.image_width} × {item.image_height}</td>
                    {!ownOnly && <td className="text-slate-400">{item.username || "Earlier version"}</td>}
                    <td>{formatDate(item.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty>
            {site ? "No analyses for this site yet." : canAnalyse ? "No analyses yet. Start one on the Satellite Analysis page." : "No analyses yet."}
          </Empty>
        )}
      </Card>
    </>
  );
}
