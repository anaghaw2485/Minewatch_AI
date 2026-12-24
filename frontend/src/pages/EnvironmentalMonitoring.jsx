import { useEffect, useState } from "react";
import { Activity, AlertTriangle, CheckCircle, Globe, Loader2, Play, Satellite } from "lucide-react";
import { request } from "../api";
import ApiImage from "../components/ApiImage";
import { Button, Card, Empty, ErrorNote, Field, PageHeader, StatCard } from "../components/ui";
import { inputClass, formatDate } from "../components/helpers";

const hasCoordinates = site => site?.latitude != null && site?.longitude != null;

function Period({ title, color, start, end, onChange, prefix }) {
  return (
    <fieldset className="p-4 sm:p-5 rounded-xl bg-[#0b1720] border border-slate-700 space-y-4">
      <legend className={`px-2 font-semibold ${color}`}>{title}</legend>
      <Field label="From" htmlFor={`${prefix}_start`}>
        <input id={`${prefix}_start`} type="date" value={start} onChange={e => onChange(`${prefix}_start`, e.target.value)} className={inputClass} />
      </Field>
      <Field label="To" htmlFor={`${prefix}_end`}>
        <input id={`${prefix}_end`} type="date" value={end} onChange={e => onChange(`${prefix}_end`, e.target.value)} className={inputClass} />
      </Field>
    </fieldset>
  );
}

function History({ siteId, version, siteName }) {
  const [state, setState] = useState({ for: null, rows: [], failed: false });

  useEffect(() => {
    let active = true;
    request(`/environmental/analyses?site_id=${siteId}`)
      .then(rows => active && setState({ for: `${siteId}:${version}`, rows, failed: false }))
      .catch(() => active && setState({ for: `${siteId}:${version}`, rows: [], failed: true }));
    return () => { active = false; };
  }, [siteId, version]);

  const loading = state.for !== `${siteId}:${version}`;
  return (
    <Card className="p-5 sm:p-6 mt-8">
      <div className="flex justify-between items-center mb-4">
        <h2 className="text-lg font-semibold">Past analyses for {siteName}</h2>
        {loading && <Loader2 className="animate-spin text-emerald-400" />}
      </div>
      {!loading && state.failed && <ErrorNote>Past analyses could not be loaded.</ErrorNote>}
      {!loading && !state.failed && !state.rows.length && <Empty>No analyses for this site yet.</Empty>}
      {state.rows.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Periods compared</th><th>NDVI change</th><th>NDWI change</th><th>Usable pixels</th><th>Run on</th></tr></thead>
            <tbody>
              {state.rows.map(item => (
                <tr key={item.id}>
                  <td>{item.comparison || `${item.start_date} to ${item.end_date}`}</td>
                  <td className="text-emerald-400">{item.mean_ndvi_change ?? "N/A"}</td>
                  <td>{item.mean_ndwi_change ?? "N/A"}</td>
                  <td>{item.common_valid_coverage_percent != null ? `${item.common_valid_coverage_percent}%` : "N/A"}</td>
                  <td>{formatDate(item.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export default function EnvironmentalMonitoring({ data, canEdit }) {
  const { sites } = data;
  const today = new Date().toISOString().slice(0, 10);
  const [chosenSite, setChosenSite] = useState("");
  const [form, setForm] = useState({
    before_start: "2020-01-01", before_end: "2020-12-31",
    after_start: "2025-01-01", after_end: today, max_cloud_coverage: 20,
  });
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [historyVersion, setHistoryVersion] = useState(0);

  const siteId = chosenSite || String(sites.find(hasCoordinates)?.id ?? "");
  const site = sites.find(s => String(s.id) === siteId);
  const update = (key, value) => setForm(previous => ({ ...previous, [key]: value }));

  const chooseSite = id => {
    setChosenSite(id);
    setResult(null);
    setError("");
  };

  const run = async () => {
    if (!hasCoordinates(site)) return setError("This site is not on the map yet. Edit the site and place it first.");
    if (form.before_start > form.before_end || form.after_start > form.after_end) return setError("Each period must start before it ends.");
    if (form.before_end >= form.after_start) return setError("The after period must start after the before period ends.");
    setLoading(true);
    setError("");
    setResult(null);
    try {
      const response = await request("/environmental/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ site_id: Number(siteId), ...form, max_cloud_coverage: Number(form.max_cloud_coverage) }),
      });
      setResult(response.analysis);
      setHistoryVersion(v => v + 1);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Environmental monitoring"
        description="Compare Sentinel-2 satellite images of a site from two periods, for vegetation (NDVI) and water (NDWI)."
      />

      <Card className="p-5 sm:p-6 space-y-6">
        <Field label="Mining site" htmlFor="env-site"
          hint={site && (hasCoordinates(site)
            ? `Area: about 5 km × 5 km around ${site.latitude}, ${site.longitude}`
            : "This site is not on the map yet.")}>
          <select id="env-site" value={siteId} onChange={e => chooseSite(e.target.value)} className={`${inputClass} md:max-w-md`}>
            {!siteId && <option value="">Choose a site</option>}
            {sites.map(s => <option key={s.id} value={s.id}>{s.site_name}{s.location ? `, ${s.location}` : ""}</option>)}
          </select>
        </Field>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <Period title="Before" color="text-emerald-400" prefix="before" start={form.before_start} end={form.before_end} onChange={update} />
          <Period title="After" color="text-cyan-400" prefix="after" start={form.after_start} end={form.after_end} onChange={update} />
        </div>

        <Field label={`Most cloud allowed: ${form.max_cloud_coverage}%`} htmlFor="clouds"
          hint="A lower limit gives clearer images, but fewer dates may qualify.">
          <input id="clouds" type="range" min="0" max="100" step="5" value={form.max_cloud_coverage}
            onChange={e => update("max_cloud_coverage", e.target.value)} className="w-full accent-emerald-400" />
        </Field>

        <ErrorNote>{error}</ErrorNote>

        {canEdit ? (
          <div>
            <Button onClick={run} disabled={loading || !siteId} className="w-full sm:w-auto">
              {loading ? <Loader2 size={18} className="animate-spin" /> : <Play size={18} />}
              {loading ? "Fetching images..." : "Run analysis"}
            </Button>
            {loading && <p className="text-xs text-slate-400 mt-3">Downloading from Copernicus can take a minute or two.</p>}
          </div>
        ) : (
          <p className="text-sm text-slate-400">Your account can view past results but not run new analyses.</p>
        )}
      </Card>

      {result && (
        <div className="space-y-6 mt-8">
          <p className="text-emerald-400 font-semibold flex gap-2 items-center"><CheckCircle size={20} /> Analysis complete for {result.site_name}</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 sm:gap-6">
            <StatCard title="Mean NDVI change" value={Number(result.mean_ndvi_change).toFixed(4)} subtitle="Vegetation index" icon={Activity} />
            <StatCard title="Mean NDWI change" value={Number(result.mean_ndwi_change).toFixed(4)} subtitle="Water index" icon={Globe} color="cyan" />
            <StatCard title="Usable pixels" value={`${result.common_valid_coverage_percent}%`} subtitle="Clear in both images" icon={Satellite} />
            <StatCard title="Vegetation loss" value={`${result.ndvi_decrease_over_0_10_percent}%`} subtitle="Pixels where NDVI fell by over 0.10" icon={AlertTriangle} color="amber" />
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {[["NDVI change map", result.ndvi_map], ["NDWI change map", result.ndwi_map]].map(([title, url]) => (
              <Card key={title} className="p-5">
                <h2 className="font-semibold mb-4">{title}</h2>
                {url
                  ? <ApiImage url={url} alt={title} className="w-full h-80 object-contain bg-white rounded-xl" />
                  : <Empty>No map was made.</Empty>}
              </Card>
            ))}
          </div>
          <Card className="p-5 flex gap-3">
            <AlertTriangle className="text-amber-400 shrink-0" />
            <div>
              <p className="font-semibold text-amber-400">Check before you conclude</p>
              <p className="text-sm text-slate-300 mt-2 leading-6">{result.warning}</p>
            </div>
          </Card>
        </div>
      )}

      {site && <History siteId={siteId} version={historyVersion} siteName={site.site_name} />}
    </>
  );
}
