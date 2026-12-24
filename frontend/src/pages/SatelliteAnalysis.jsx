import { useEffect, useRef, useState } from "react";
import { Activity, BarChart3, CheckCircle, ImagePlus, Loader2, Play, ScanLine } from "lucide-react";
import { request } from "../api";
import ApiImage from "../components/ApiImage";
import { Button, Card, ErrorNote, Field, PageHeader, StatCard } from "../components/ui";
import { inputClass } from "../components/helpers";

const MAX_MB = 25;

function UploadBox({ title, image, onChoose, onRemove }) {
  return (
    <Card className="p-5">
      <h2 className="font-semibold mb-4">{title}</h2>
      <label className="h-56 sm:h-64 border-2 border-dashed border-slate-700 hover:border-emerald-500/50 rounded-xl flex items-center justify-center overflow-hidden cursor-pointer">
        {image ? (
          <img src={image.preview} alt={title} className="w-full h-full object-contain" />
        ) : (
          <span className="text-center px-4">
            <ImagePlus size={36} className="mx-auto text-emerald-400 mb-3" />
            <span className="block text-sm">Choose an image</span>
            <span className="block text-xs text-slate-500 mt-1">JPG or PNG, up to {MAX_MB} MB</span>
          </span>
        )}
        <input type="file" accept="image/*" className="sr-only" onChange={e => onChoose(e.target.files[0])} />
      </label>
      {image && (
        <button type="button" onClick={onRemove} className="text-red-400 text-xs mt-3">Remove image</button>
      )}
    </Card>
  );
}

export default function SatelliteAnalysis({ data, refresh }) {
  const { sites } = data;
  const [chosenSite, setChosenSite] = useState("");
  const [images, setImages] = useState({ before: null, after: null });
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const siteId = chosenSite || String(sites[0]?.id ?? "");

  // Previews use memory until they are released.
  const previews = useRef({});
  useEffect(() => () => Object.values(previews.current).forEach(url => url && URL.revokeObjectURL(url)), []);

  const replace = (key, image) => {
    if (previews.current[key]) URL.revokeObjectURL(previews.current[key]);
    previews.current[key] = image?.preview;
    setImages(previous => ({ ...previous, [key]: image }));
    setResult(null);
  };

  const choose = (key, file) => {
    if (!file) return;
    if (!file.type.startsWith("image/")) return setError("That file is not an image.");
    if (file.size > MAX_MB * 1024 * 1024) return setError(`Images must be below ${MAX_MB} MB.`);
    replace(key, { file, preview: URL.createObjectURL(file) });
    setError("");
  };

  const run = async () => {
    if (!images.before || !images.after || !siteId) {
      setError("Choose a site and both images.");
      return;
    }
    setLoading(true);
    setError("");
    setResult(null);
    try {
      const form = new FormData();
      form.append("before_image", images.before.file);
      form.append("after_image", images.after.file);
      form.append("site_id", siteId);
      setResult(await request("/analyze", { method: "POST", body: form }));
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Satellite analysis"
        description="Upload a before and an after image of the same area. The AI model marks the pixels that changed."
      />

      <Card className="p-5 sm:p-6 mb-6">
        <Field label="Mining site" htmlFor="analysis-site">
          <select id="analysis-site" value={siteId} onChange={e => setChosenSite(e.target.value)}
            className={`${inputClass} md:max-w-md`}>
            {!sites.length && <option value="">No sites yet</option>}
            {sites.map(site => <option key={site.id} value={site.id}>{site.site_name}</option>)}
          </select>
        </Field>
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
        {["before", "after"].map(key => (
          <UploadBox key={key} title={key === "before" ? "Before image" : "After image"} image={images[key]}
            onChoose={file => choose(key, file)}
            onRemove={() => replace(key, null)} />
        ))}
      </div>

      <Card className="p-5 sm:p-6 mb-7 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="font-semibold text-lg">Run change detection</h2>
            <p className="text-xs text-slate-400 mt-1">Both images must have the same size in pixels.</p>
          </div>
          <Button onClick={run} disabled={loading || !sites.length} className="w-full sm:w-auto">
            {loading ? <Loader2 size={18} className="animate-spin" /> : <Play size={18} />}
            {loading ? "Analysing..." : "Run analysis"}
          </Button>
        </div>
        <ErrorNote>{error}</ErrorNote>
      </Card>

      {result && (
        <div className="space-y-6">
          <p className="text-emerald-400 font-semibold flex gap-2 items-center"><CheckCircle size={20} /> Analysis complete</p>
          {result.resized && (
            <p className="text-sm text-slate-400 -mt-3">
              The images were {result.original_dimensions.width} × {result.original_dimensions.height} pixels and
              were analysed at {result.image_dimensions.width} × {result.image_dimensions.height} to keep the server fast.
            </p>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 sm:gap-6">
            <StatCard title="Changed area" value={`${result.metrics.changed_area_percentage}%`}
              subtitle="Of all pixels" icon={Activity} />
            <StatCard title="Changed pixels" value={Number(result.metrics.changed_pixels).toLocaleString()}
              subtitle="Marked as changed" icon={ScanLine} />
            <StatCard title="Total pixels" value={Number(result.metrics.total_pixels).toLocaleString()}
              subtitle="Analysed" icon={ImagePlus} />
            <StatCard title="Threshold" value={Number(result.threshold).toFixed(2)}
              subtitle="Model decision threshold" icon={BarChart3} />
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {[["Change mask", result.results.mask_url], ["Changes on the after image", result.results.overlay_url]].map(([title, url]) => (
              <Card key={title} className="p-5">
                <h2 className="font-semibold mb-4">{title}</h2>
                <ApiImage url={url} alt={title} className="w-full h-72 object-contain bg-[#08151c] rounded-xl" />
              </Card>
            ))}
          </div>
          <Card className="p-5">
            <p className="text-amber-400 font-semibold">Check before you conclude</p>
            <p className="text-sm text-slate-400 mt-2">
              These are model predictions and include false alarms. Review them before drawing conclusions
              about mining expansion or environmental damage.
            </p>
          </Card>
        </div>
      )}
    </>
  );
}
