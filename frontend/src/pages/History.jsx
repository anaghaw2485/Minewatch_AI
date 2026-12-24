import { Card, Empty, PageHeader } from "../components/ui";
import { formatDate } from "../components/helpers";

export default function History({ data }) {
  const { analyses } = data;
  return (
    <>
      <PageHeader title="Analysis history" description="Every before-and-after image analysis." />
      <Card className="p-2 sm:p-4">
        {analyses.length ? (
          <div className="table-wrap">
            <table>
              <thead><tr><th>#</th><th>Site</th><th>Changed</th><th>Image size</th><th>Model</th><th>Date</th></tr></thead>
              <tbody>
                {analyses.map(item => (
                  <tr key={item.id}>
                    <td className="text-slate-500">{item.id}</td>
                    <td>{item.site_name || "No site"}</td>
                    <td className="text-emerald-400">{item.changed_area_percentage}%</td>
                    <td>{item.image_width} × {item.image_height}</td>
                    <td className="text-slate-400">{item.model_name}</td>
                    <td>{formatDate(item.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <Empty>No analyses yet.</Empty>}
      </Card>
    </>
  );
}
