import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Activity, BarChart3, Satellite } from "lucide-react";
import ChangeChart from "../components/ChangeChart";
import { Card, PageHeader, StatCard } from "../components/ui";
import { tooltipStyle } from "../components/helpers";

const average = values => (values.length ? values.reduce((a, b) => a + b, 0) / values.length : 0);
const changeOf = analysis => Number(analysis.changed_area_percentage || 0);

export default function Analytics({ data }) {
  const { analyses, sites } = data;
  const bySite = sites.map(site => {
    const records = analyses.filter(a => Number(a.site_id) === Number(site.id));
    return { id: site.id, name: site.site_name, analyses: records.length, change: Number(average(records.map(changeOf)).toFixed(2)) };
  });
  const analysed = bySite.filter(site => site.analyses);

  return (
    <>
      <PageHeader title="Analytics" description="How much change the image analyses found, overall and per site." />
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 sm:gap-6 mb-6">
        <StatCard title="Analyses" value={analyses.length} subtitle="Completed" icon={Satellite} />
        <StatCard title="Average change" value={`${average(analyses.map(changeOf)).toFixed(2)}%`} subtitle="Across all analyses" icon={Activity} />
        <StatCard title="Largest change" value={`${Math.max(0, ...analyses.map(changeOf)).toFixed(2)}%`} subtitle="In one analysis" icon={BarChart3} color="amber" />
      </div>

      <Card className="p-5 sm:p-6 mb-6">
        <h2 className="font-semibold text-lg mb-5">Average change per site</h2>
        <div className="h-72">
          {analysed.length ? (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analysed} margin={{ left: -15, right: 5 }}>
                <CartesianGrid stroke="#263b43" strokeDasharray="3 3" />
                <XAxis dataKey="name" stroke="#91a5b2" fontSize={12} />
                <YAxis stroke="#91a5b2" unit="%" fontSize={12} />
                <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(16,217,154,.06)" }} formatter={value => [`${value}%`, "Average change"]} />
                <Bar dataKey="change" fill="#10d99a" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : <div className="h-full flex items-center justify-center text-sm text-slate-500">No site has been analysed yet</div>}
        </div>
      </Card>

      <ChangeChart analyses={analyses} />

      <Card className="p-2 sm:p-4 mt-6">
        <div className="table-wrap">
          <table>
            <thead><tr><th>Site</th><th>Analyses</th><th>Average change</th></tr></thead>
            <tbody>
              {bySite.map(site => (
                <tr key={site.id}>
                  <td>{site.name}</td>
                  <td>{site.analyses}</td>
                  <td className="text-emerald-400">{site.analyses ? `${site.change}%` : "N/A"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  );
}
