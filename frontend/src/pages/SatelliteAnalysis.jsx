import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Activity, AlertTriangle, BarChart3, CheckCircle, Circle, FileArchive, ImagePlus, Loader2,
  Play, RotateCcw, ScanLine, Upload, X,
} from "lucide-react";
import { imageByteBudget, request, serverFeatures, upload } from "../api";
import ApiImage from "../components/ApiImage";
import { Button, Card, ErrorNote, Field, PageHeader, SecondaryButton, StatCard } from "../components/ui";
import { formatDate, groupSites, inputClass } from "../components/helpers";
import SiteOptions, { SiteSummary } from "../components/SiteOptions";
import { isTiff, shrinkImage } from "../components/shrinkImage";

const STAGES = [
  ["received", "Images received"],
  ["preprocessing", "Preparing images"],
  ["inference", "Running the model"],
  ["results", "Saving results"],
  ["done", "Done"],
];
const FORMATS = "JPG, PNG, TIFF or WebP, any size";
const active = job => job.status === "queued" || job.status === "running";

function DropZone({ title, accept, hint, busy, preview, footer, onFile, icon: Icon = ImagePlus }) {
  const [over, setOver] = useState(false);
  const drop = e => {
    e.preventDefault();
    setOver(false);
    if (e.dataTransfer.files[0]) onFile(e.dataTransfer.files[0]);
  };
  return (
    <Card className="p-5">
      <h2 className="font-semibold mb-4">{title}</h2>
      <label onDragOver={e => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}
        className={`h-56 sm:h-64 border-2 border-dashed rounded-xl flex items-center justify-center overflow-hidden cursor-pointer
          ${over ? "border-emerald-400 bg-emerald-500/5" : "border-slate-700 hover:border-emerald-500/50"}`}>
        {busy ? (
          <span className="text-sm text-slate-400 flex items-center gap-2"><Loader2 size={18} className="animate-spin" /> Preparing...</span>
        ) : preview || (
          <span className="text-center px-4">
            <Icon size={36} className="mx-auto text-emerald-400 mb-3" />
            <span className="block text-sm">Drop a file here or click to choose</span>
            <span className="block text-xs text-slate-500 mt-1">{hint}</span>
          </span>
        )}
        <input type="file" accept={accept} className="sr-only" disabled={busy}
          onChange={e => { if (e.target.files[0]) onFile(e.target.files[0]); e.target.value = ""; }} />
      </label>
      {footer}
    </Card>
  );
}

function JobSteps({ job }) {
  const reached = STAGES.findIndex(([key]) => key === job.stage);
  return (
    <ol className="flex flex-wrap gap-x-5 gap-y-2 text-xs">
      {STAGES.map(([key, label], index) => {
        const done = job.status === "done" || index < reached;
        const current = active(job) && index === reached;
        return (
          <li key={key} className={`flex items-center gap-1.5 ${done ? "text-emerald-400" : current ? "text-slate-100" : "text-slate-500"}`}>
            {done ? <CheckCircle size={14} /> : current ? <Loader2 size={14} className="animate-spin" /> : <Circle size={14} />}
            {label}
          </li>
        );
      })}
    </ol>
  );
}

function JobRow({ job, selected, onSelect, onRetry }) {
  const status = {
    queued: job.queue_position ? `Waiting · ${job.queue_position} ahead` : "Starting",
    running: "Running",
    done: "Done",
    failed: "Failed",
  }[job.status];
  return (
    <li className={`py-4 border-t border-slate-800 first:border-t-0 ${selected ? "bg-emerald-500/5 -mx-5 px-5" : ""}`}>
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <button type="button" onClick={onSelect} className="text-left min-w-0">
          <span className="block text-sm font-medium truncate">{job.before_filename} → {job.after_filename}</span>
          <span className="block text-xs text-slate-500">{formatDate(job.created_at)}</span>
        </button>
        <span className={`text-xs px-2 py-1 rounded-full ${job.status === "failed" ? "bg-red-500/15 text-red-300"
          : job.status === "done" ? "bg-emerald-500/15 text-emerald-300" : "bg-sky-500/15 text-sky-300"}`}>
          {status}
        </span>
      </div>
      {job.status === "failed" ? (
        <div className="flex flex-wrap items-center gap-3 text-sm text-red-300">
          <AlertTriangle size={15} /> {job.error}
          {onRetry && <SecondaryButton onClick={onRetry} className="py-1.5"><RotateCcw size={14} /> Try again</SecondaryButton>}
        </div>
      ) : <JobSteps job={job} />}
    </li>
  );
}

function Result({ result }) {
  return (
    <div className="space-y-6">
      <div>
        <p className="text-emerald-400 font-semibold flex gap-2 items-center"><CheckCircle size={20} /> Analysis complete</p>
        {result.resized && (
          <p className="text-sm text-amber-300 mt-2">
            These images were {result.original_dimensions.width} × {result.original_dimensions.height} pixels and were
            analysed at {result.image_dimensions.width} × {result.image_dimensions.height} to fit the server. The model is
            less accurate on shrunk images, so it may miss changes.
          </p>
        )}
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 sm:gap-6">
        <StatCard title="Changed area" value={`${result.metrics.changed_area_percentage}%`} subtitle="Of all pixels" icon={Activity} />
        <StatCard title="Changed pixels" value={Number(result.metrics.changed_pixels).toLocaleString()} subtitle="Marked as changed" icon={ScanLine} />
        <StatCard title="Image analysed" value={`${result.image_dimensions.width} × ${result.image_dimensions.height}`}
          subtitle={`${Number(result.metrics.total_pixels).toLocaleString()} pixels`} icon={ImagePlus} />
        <StatCard title="Threshold" value={Number(result.threshold).toFixed(2)} subtitle="Pixel probability needed" icon={BarChart3} />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {[
          ["Before", result.results.before_url],
          ["After", result.results.after_url],
          ["Change mask (white = changed)", result.results.mask_url],
          ["Changes marked in red on the after image", result.results.overlay_url],
        ].filter(([, url]) => url).map(([title, url]) => (
          <Card key={title} className="p-5">
            <h2 className="font-semibold mb-4">{title}</h2>
            <ApiImage url={url} alt={title} className="w-full h-72 object-contain bg-[#08151c] rounded-xl" />
          </Card>
        ))}
      </div>
      <Card className="p-5">
        <p className="text-amber-400 font-semibold">How to read this</p>
        <p className="text-sm text-slate-400 mt-2">
          Red areas are pixels the model thinks changed between the two images: new pits, spoil heaps, cleared land or water.
          Across all held-out test sites only about one in three marked pixels was a real change (it varies a lot by site), so check each area before drawing
          conclusions about mining expansion or environmental damage. Download the PDF report from the Reports page.
        </p>
      </Card>
    </div>
  );
}

export default function SatelliteAnalysis({ data, refresh }) {
  const { sites } = data;
  const [params, setParams] = useSearchParams();
  const [chosenSite, setChosenSite] = useState(() => params.get("site") || "");
  const [mode, setMode] = useState("pair");
  const [images, setImages] = useState({ before: null, after: null });
  const [preparing, setPreparing] = useState({});
  const [zip, setZip] = useState(null);
  const [zipReport, setZipReport] = useState(null);
  const [progress, setProgress] = useState(null);
  const [error, setError] = useState("");
  const [jobs, setJobs] = useState([]);
  const [lastPair, setLastPair] = useState({});
  const [features, setFeatures] = useState({ background_jobs: true, zip_datasets: true });
  useEffect(() => { serverFeatures().then(setFeatures); }, []);
  const selectedJob = params.get("job");
  const siteId = chosenSite || String(groupSites(sites)[0]?.[1][0]?.id ?? "");

  // Previews use memory until they are released.
  const previews = useRef({});
  useEffect(() => () => Object.values(previews.current).forEach(url => url && URL.revokeObjectURL(url)), []);

  const setImage = (key, image) => {
    if (previews.current[key]) URL.revokeObjectURL(previews.current[key]);
    previews.current[key] = image?.preview;
    setImages(previous => ({ ...previous, [key]: image }));
  };

  const chooseImage = async (key, file) => {
    if (!file.type.startsWith("image/") && !isTiff(file)) return setError(`${file.name} is not an image. Use ${FORMATS}.`);
    setError("");
    setPreparing(previous => ({ ...previous, [key]: true }));
    try {
      const image = await shrinkImage(file, { maxBytes: await imageByteBudget() });
      setImage(key, { ...image, name: file.name, preview: URL.createObjectURL(image.file) });
    } catch (err) {
      setError(err.forUser ? err.message : `${file.name} could not be opened. It may be damaged; try saving it again as JPG or PNG.`);
    } finally {
      setPreparing(previous => ({ ...previous, [key]: false }));
    }
  };

  const loadJobs = useCallback(async () => {
    try {
      const list = await request("/analysis-jobs");
      setJobs(previous => {
        const finished = list.some(job => job.status === "done" && previous.find(p => p.id === job.id && active(p)));
        if (finished) refresh();
        return list;
      });
    } catch (err) {
      console.error("Could not load analyses:", err);
    }
  }, [refresh]);

  const anyActive = jobs.some(active);
  useEffect(() => {
    const first = setTimeout(loadJobs, 0);
    const timer = setInterval(loadJobs, anyActive ? 2000 : 15000);
    return () => { clearTimeout(first); clearInterval(timer); };
  }, [loadJobs, anyActive]);

  const selectJob = id => setParams(id ? { job: id } : {}, { replace: true });

  const sendPair = async pair => {
    const form = new FormData();
    form.append("before_image", pair.before.file, pair.before.name);
    form.append("after_image", pair.after.file, pair.after.name);
    if (siteId) form.append("site_id", siteId);
    setError("");
    setProgress(0);
    try {
      const job = await upload("/analysis-jobs", form, setProgress);
      setLastPair(previous => ({ ...previous, [job.id]: pair }));
      selectJob(job.id);
      await loadJobs();
    } catch (err) {
      setError(err.message);
    } finally {
      setProgress(null);
    }
  };

  const runPair = () => {
    if (!images.before || !images.after) return setError("Choose both a before and an after image.");
    sendPair(images);
  };

  const runZip = async () => {
    if (!zip) return setError("Choose a ZIP file first.");
    const form = new FormData();
    form.append("dataset", zip);
    if (siteId) form.append("site_id", siteId);
    setError("");
    setZipReport(null);
    setProgress(0);
    try {
      const report = await upload("/analysis-jobs/zip", form, setProgress);
      setZipReport(report);
      if (report.jobs[0]) selectJob(report.jobs[0].id);
      await loadJobs();
    } catch (err) {
      setError(err.message);
    } finally {
      setProgress(null);
    }
  };

  const shown = jobs.find(job => job.id === selectedJob) || jobs.find(job => job.status === "done" && job.result);
  const sending = progress !== null;

  return (
    <>
      <PageHeader
        title="Satellite analysis"
        description="Upload a before and an after image of the same area. The AI model marks the pixels that changed."
      />

      <Card className="p-5 sm:p-6 mb-6">
        <Field label="Mining site" htmlFor="analysis-site">
          <select id="analysis-site" value={siteId} onChange={e => setChosenSite(e.target.value)} className={`${inputClass} md:max-w-md`}>
            {!sites.length && <option value="">No sites yet</option>}
            <SiteOptions sites={sites} />
          </select>
        </Field>
        <SiteSummary site={sites.find(site => String(site.id) === siteId)} />
      </Card>

      <div role="tablist" className="inline-flex gap-1 p-1 mb-6 rounded-lg bg-[#0b1720] border border-slate-800">
        {[["pair", "One image pair"], ...(features.zip_datasets ? [["zip", "ZIP dataset"]] : [])].map(([key, label]) => (
          <button key={key} type="button" role="tab" aria-selected={mode === key} onClick={() => { setMode(key); setError(""); }}
            className={`px-4 py-2 rounded-md text-sm ${mode === key ? "bg-emerald-500/15 text-emerald-300" : "text-slate-400"}`}>
            {label}
          </button>
        ))}
      </div>

      {mode === "pair" ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
          {["before", "after"].map(key => {
            const image = images[key];
            return (
              <DropZone key={key} title={key === "before" ? "Before image" : "After image"} accept="image/*" hint={FORMATS}
                busy={preparing[key]} onFile={file => chooseImage(key, file)}
                preview={image && (image.unopened
                  ? <span className="text-sm text-slate-400 px-4 text-center">TIFF chosen. This browser cannot preview it; the server will read it.</span>
                  : <img src={image.preview} alt={`${key} preview`} className="w-full h-full object-contain" />)}
                footer={image && (
                  <div className="flex items-center justify-between gap-3 mt-3 text-xs">
                    <button type="button" onClick={() => setImage(key, null)} className="text-red-400 flex items-center gap-1"><X size={14} /> Remove</button>
                    <span className="text-slate-500 truncate">
                      {image.name}{!image.unopened && ` · ${image.width} × ${image.height}`}{image.shrunkFrom && " (shrunk to fit the server)"}
                    </span>
                  </div>
                )} />
            );
          })}
        </div>
      ) : (
        <div className="mb-6">
          <DropZone title="ZIP dataset" accept=".zip,application/zip" icon={FileArchive}
            hint="One folder per area with before + after images (or im1 + im2), or files named name_before / name_after."
            onFile={file => { setZip(file); setZipReport(null); setError(""); }}
            preview={zip && <span className="text-sm flex items-center gap-2"><FileArchive className="text-emerald-400" /> {zip.name} · {(zip.size / 1048576).toFixed(1)} MB</span>}
            footer={zip && <button type="button" onClick={() => setZip(null)} className="text-red-400 text-xs mt-3 flex items-center gap-1"><X size={14} /> Remove</button>} />
          {zipReport && (
            <Card className="p-5 mt-4">
              <p className="font-semibold">{zipReport.jobs.length} pairs queued · {zipReport.rejected.length} files not used</p>
              {zipReport.rejected.length > 0 && (
                <ul className="text-sm text-slate-400 mt-3 space-y-1 max-h-48 overflow-y-auto">
                  {zipReport.rejected.map(row => <li key={row.file}><span className="text-slate-200">{row.file}</span>: {row.reason}</li>)}
                </ul>
              )}
            </Card>
          )}
        </div>
      )}

      <Card className="p-5 sm:p-6 mb-7 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="font-semibold text-lg">Run change detection</h2>
            <p className="text-xs text-slate-400 mt-1">
              {mode === "pair"
                ? "Use two images of the same area. If their sizes differ a little, the after image is matched to the before image."
                : "Each before/after pair in the ZIP becomes its own analysis. Files that cannot be used are listed with the reason."}
            </p>
          </div>
          <Button onClick={mode === "pair" ? runPair : runZip} disabled={sending} className="px-7">
            {sending ? <Loader2 size={18} className="animate-spin" /> : mode === "pair" ? <Play size={18} /> : <Upload size={18} />}
            {sending ? (progress >= 1 ? "Analysing on the server… up to a few minutes" : `Uploading ${Math.round(progress * 100)}%`) : mode === "pair" ? "Run analysis" : "Queue dataset"}
          </Button>
        </div>
        {sending && (
          <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden" role="progressbar" aria-valuenow={Math.round(progress * 100)}>
            <div className="h-full bg-emerald-400 transition-all" style={{ width: `${progress * 100}%` }} />
          </div>
        )}
        <ErrorNote>{error}</ErrorNote>
      </Card>

      {jobs.length > 0 && (
        <Card className="p-5 mb-7">
          <h2 className="font-semibold mb-2">Your recent analyses</h2>
          <ul>
            {jobs.slice(0, 8).map(job => (
              <JobRow key={job.id} job={job} selected={shown?.id === job.id} onSelect={() => selectJob(job.id)}
                onRetry={lastPair[job.id] ? () => sendPair(lastPair[job.id]) : null} />
            ))}
          </ul>
        </Card>
      )}

      {shown?.status === "done" && shown.result && <Result result={shown.result} />}
    </>
  );
}
