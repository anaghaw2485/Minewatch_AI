import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Brain, CheckCircle, Layers, Loader2, Play, Satellite, Target } from "lucide-react";
import { imageByteBudget, upload } from "../api";
import { shrinkImage } from "../components/shrinkImage";
import { Card, ErrorNote, PageHeader } from "../components/ui";

const VIEWS = [
  ["before", "Before"],
  ["after", "After"],
  ["overlay", "Model prediction"],
  ["comparison", "Prediction vs. truth"],
];

const percent = value => `${Math.round(value * 100)}%`;

function Steps() {
  const steps = [
    [Satellite, "Two images", "A before and an after satellite image of the same mine."],
    [Brain, "Siamese U-Net", "Reads both images with shared weights and scores every pixel for change."],
    [Layers, "Change map", "Pixels above the decision threshold are marked as changed."],
    [Target, "Review", "Analysts check the marked areas: the model makes mistakes."],
  ];
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
      {steps.map(([Icon, title, text], index) => (
        <Card key={title} className="p-5">
          <p className="text-xs text-emerald-400 font-semibold mb-2">STEP {index + 1}</p>
          <Icon className="text-emerald-400 mb-2" size={22} />
          <p className="font-semibold">{title}</p>
          <p className="text-sm text-slate-400 mt-1">{text}</p>
        </Card>
      ))}
    </div>
  );
}

function Score({ label, value, help }) {
  return (
    <div className="glass-panel p-4">
      <p className="text-xs text-slate-400">{label}</p>
      <p className="text-2xl font-bold mt-1">{value}</p>
      <p className="text-xs text-slate-500 mt-1">{help}</p>
    </div>
  );
}

export default function Demo({ user }) {
  const [demo, setDemo] = useState(null);
  const [failed, setFailed] = useState(false);
  const [chosen, setChosen] = useState(0);
  const [view, setView] = useState("overlay");
  const [live, setLive] = useState({ busy: false, error: "" });
  const navigate = useNavigate();
  const canRun = user && user.role !== "viewer";

  useEffect(() => {
    fetch("/demo/demo.json").then(r => r.json()).then(setDemo).catch(() => setFailed(true));
  }, []);

  if (failed) return <ErrorNote>The demo files could not be loaded.</ErrorNote>;
  if (!demo) return <p className="text-slate-400 flex gap-2"><Loader2 className="animate-spin" /> Loading the demo...</p>;

  const sample = demo.samples[chosen];
  const tested = demo.test_results;

  const runLive = async () => {
    setLive({ busy: true, error: "" });
    try {
      const form = new FormData();
      const maxBytes = await imageByteBudget();
      for (const side of ["before", "after"]) {
        const blob = await (await fetch(sample.live_images[side])).blob();
        const original = new File([blob], `${sample.location}_${side}.jpg`, { type: "image/jpeg" });
        const { file } = await shrinkImage(original, { maxBytes });
        form.append(`${side}_image`, file, original.name);
      }
      const job = await upload("/analysis-jobs", form);
      navigate(`/analysis?job=${job.id}`);
    } catch (err) {
      setLive({ busy: false, error: err.message });
    }
  };

  return (
    <>
      <PageHeader
        title="Try MineWatch AI"
        description="Real results from the trained model on mining sites it never saw during training. Ready instantly: nothing to upload."
      />
      <Steps />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
        {demo.samples.map((item, index) => (
          <button key={item.id} type="button" onClick={() => setChosen(index)} aria-pressed={index === chosen}
            className={`glass-card p-3 text-left ${index === chosen ? "border-emerald-500/60" : ""}`}>
            <img src={item.images.after} alt="" className="w-full h-32 object-cover rounded-lg mb-3" loading="lazy" />
            <p className="font-semibold">{item.title}</p>
            <p className="text-xs text-slate-400">MineNetCD test location {item.location} · Dice {item.scores.dice.toFixed(2)}</p>
          </button>
        ))}
      </div>

      <Card className="p-5 sm:p-6 mb-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="font-semibold text-lg">{sample.title}</h2>
            <p className="text-sm text-slate-400">{sample.summary}</p>
          </div>
          <div role="tablist" className="flex flex-wrap gap-1 p-1 rounded-lg bg-[#0b1720] border border-slate-800">
            {VIEWS.map(([key, label]) => (
              <button key={key} type="button" role="tab" aria-selected={view === key} onClick={() => setView(key)}
                className={`px-3 py-1.5 rounded-md text-sm ${view === key ? "bg-emerald-500/15 text-emerald-300" : "text-slate-400"}`}>
                {label}
              </button>
            ))}
          </div>
        </div>

        <img src={sample.images[view]} alt={`${sample.title}: ${view}`}
          className="w-full max-h-[34rem] object-contain bg-[#08151c] rounded-xl" />
        <p className="text-xs text-slate-400 mt-3">
          {view === "overlay" && "Red: pixels the model marked as changed."}
          {view === "comparison" && (
            <>
              <span className="text-yellow-300">Yellow</span>: found correctly ·{" "}
              <span className="text-red-400">red</span>: false alarm ·{" "}
              <span className="text-green-400">green</span>: missed. Truth is the dataset's hand-drawn reference.
            </>
          )}
          {(view === "before" || view === "after") && `Shown smaller; analysed at ${sample.analysed_size.join(" × ")} pixels.`}
        </p>

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mt-5">
          <Score label="Precision" value={percent(sample.scores.precision)} help="Marked pixels that truly changed" />
          <Score label="Recall" value={percent(sample.scores.recall)} help="Real changes the model found" />
          <Score label="Dice score" value={sample.scores.dice.toFixed(2)} help="Overall overlap, 0 to 1" />
          <Score label="Changed area" value={`${sample.changed_percent}%`} help={`Truth: ${sample.true_changed_percent}% of the image`} />
        </div>

        {sample.live_images && (
          <div className="mt-5 pt-5 border-t border-slate-800 flex flex-wrap items-center gap-3 justify-between">
            <p className="text-sm text-slate-400">
              Run this pair through the live server yourself ({sample.original_size.join(" × ")} pixels).
            </p>
            {canRun ? (
              <button type="button" onClick={runLive} disabled={live.busy}
                className="btn-primary flex items-center gap-2 disabled:opacity-50">
                {live.busy ? <Loader2 size={18} className="animate-spin" /> : <Play size={18} />}
                {live.busy ? "Running the analysis..." : "Run it live"}
              </button>
            ) : (
              <Link to="/" className="btn-primary">{user ? "Needs an analyst account" : "Sign up to run it live"}</Link>
            )}
          </div>
        )}
        <ErrorNote>{live.error}</ErrorNote>
      </Card>

      <Card className="p-5 sm:p-6">
        <h2 className="font-semibold flex items-center gap-2"><CheckCircle size={18} className="text-emerald-400" /> How good is the model overall?</h2>
        <p className="text-sm text-slate-400 mt-2">
          Tested on all {tested.locations} MineNetCD locations held out from training: precision {percent(tested.precision)},
          recall {percent(tested.recall)}, Dice {tested.dice.toFixed(2)} over all pixels, and {tested.mean_dice_per_location.toFixed(2)} on
          average per location. It works well on some sites and poorly on others, so treat its output as a guide for human
          review, not a measurement. Model: {demo.model}, threshold {demo.threshold}.
        </p>
        <p className="text-xs text-slate-500 mt-3">
          Sample images: MineNetCD dataset (Yu et al.), used here for demonstration. The precomputed results above were made
          by this model with <code>ml/make_demo.py</code>.
        </p>
      </Card>
    </>
  );
}
