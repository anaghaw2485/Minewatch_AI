import { useState, useEffect, useCallback } from "react";
import {
  LayoutDashboard, Satellite, Mountain, Activity, Bell,
  FileText, AlertTriangle, ScanLine, ImagePlus, X, Play,
  Loader2, CheckCircle, BarChart3, RefreshCw, Search,
  Plus, Pencil, Trash2, MapPin, Globe, Clock, Database,
  Save, RotateCcw, Menu, LogOut, ChevronRight, Download
} from "lucide-react";

import {
  MapContainer, TileLayer, Marker, Popup, useMap, useMapEvents
} from "react-leaflet";

import L from "leaflet";
import "leaflet/dist/leaflet.css";

import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, BarChart, Bar
} from "recharts";

import { getToken, logout, request, requestFile, setLoggedOutHandler } from "./api";
import ApiImage from "./ApiImage";
import Login from "./Login";

const navigation = [
  { name: "Overview", icon: LayoutDashboard },
  { name: "Satellite Analysis", icon: Satellite },
  { name: "Mining Sites", icon: Mountain },
  { name: "Interactive Map", icon: Globe },
  { name: "Change Detection", icon: ScanLine },
  { name: "Environmental Monitoring", icon: Activity },
  { name: "Environmental Alerts", icon: AlertTriangle },
  { name: "Analytics", icon: Activity },
  { name: "Reports", icon: FileText }
];

const dateFormat = (date) =>
  date ? new Date(date.replace(" ", "T") + "Z").toLocaleString() : "N/A";

function Button({ children, onClick, className = "", disabled = false }) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`btn-primary flex items-center justify-center gap-2 disabled:opacity-50 ${className}`}
    >
      {children}
    </button>
  );
}

function Card({ children, className = "" }) {
  return <div className={`glass-card ${className}`}>{children}</div>;
}

function StatCard({ title, value, subtitle, icon: Icon, color = "emerald" }) {
  return (
    <Card className="p-6">
      <div className="flex justify-between items-start">
        <div>
          <p className="text-sm text-slate-400">{title}</p>
          <h2 className="text-3xl font-bold mt-4">{value}</h2>
          <p className="text-xs text-slate-500 mt-2">{subtitle}</p>
        </div>
        <div className={`p-3 rounded-xl bg-${color}-500/10`}>
          <Icon size={23} className={`text-${color}-400`} />
        </div>
      </div>
    </Card>
  );
}

function ChangeChart({ analyses }) {
  const data = [...analyses].reverse().slice(-10).map((item, i) => ({
    name: `Analysis ${i + 1}`,
    change: Number(item.changed_area_percentage || 0)
  }));

  return (
    <Card className="p-6">
      <h3 className="font-semibold text-lg">Change Detection Trend</h3>
      <p className="text-xs text-slate-500 mt-1 mb-6">
        Predicted pixel changes across recent analyses
      </p>
      <div className="h-72">
        {data.length ? (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data}>
              <defs>
                <linearGradient id="greenGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#10d99a" stopOpacity={0.4} />
                  <stop offset="100%" stopColor="#10d99a" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="#263b43" strokeDasharray="3 3" />
              <XAxis dataKey="name" stroke="#91a5b2" />
              <YAxis stroke="#91a5b2" unit="%" />
              <Tooltip contentStyle={{
                background: "#10232b",
                border: "1px solid #28534e",
                borderRadius: 12,
                color: "#fff"
              }} />
              <Area
                dataKey="change"
                stroke="#10d99a"
                fill="url(#greenGradient)"
                strokeWidth={3}
              />
            </AreaChart>
          </ResponsiveContainer>
        ) : (
          <div className="h-full flex items-center justify-center text-slate-500">
            No analysis data available
          </div>
        )}
      </div>
    </Card>
  );
}

/* ================= OVERVIEW ================= */

function Overview({ stats, analyses, loading, refresh, goAnalysis, canEdit }) {
  return (
    <div className="page-content w-full p-8 fade-in space-y-8">

      <section className="mining-hero mb-9">
        <div className="mining-hero-content">
          <div className="hero-eyebrow">
            <span className="status-dot" />
            INTELLIGENT MINING MONITORING
          </div>

          <h2>
            MineWatch <span>AI Intelligence</span>
          </h2>

          <p>
            AI-powered satellite monitoring for mining activity,
            land-use changes and environmental insights.
          </p>

          {canEdit && <Button onClick={goAnalysis} className="mt-6">
            <Satellite size={18} /> Start New Analysis
          </Button>}
        </div>
        <div className="hero-image-label">
          SATELLITE POWERED SITE INTELLIGENCE
        </div>
      </section>

      <div className="flex flex-wrap justify-between items-center gap-4 mb-7">
        <div>
          <h2 className="text-2xl font-bold">Mining Intelligence Overview</h2>
          <p className="text-sm text-slate-400 mt-2">
            Monitor mining sites and environmental changes.
          </p>
        </div>
        <button
          onClick={refresh}
          className="glass-panel p-3 text-emerald-400"
        >
          <RefreshCw size={19} />
        </button>
      </div>

      {loading ? (
        <div className="py-20 text-center text-emerald-400">
          <Loader2 className="animate-spin inline mr-2" />
          Loading dashboard...
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-6">
            <StatCard
              title="Total Mining Sites"
              value={stats.total_sites ?? 0}
              subtitle="Registered monitoring sites"
              icon={Mountain}
            />
            <StatCard
              title="Satellite Analyses"
              value={stats.total_analyses ?? 0}
              subtitle="Completed analyses"
              icon={Satellite}
            />
            <StatCard
              title="Average Detected Change"
              value={`${stats.average_change_percentage ?? 0}%`}
              subtitle="Predicted pixel change"
              icon={ScanLine}
              color="cyan"
            />
            <StatCard
              title="Environmental Alerts"
              value={stats.open_alerts ?? 0}
              subtitle="Alerts requiring review"
              icon={AlertTriangle}
              color="amber"
            />
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-3 gap-6 mt-8">
            <div className="xl:col-span-2">
              <ChangeChart analyses={analyses} />
            </div>

            <Card className="p-6">
              <h3 className="font-semibold text-lg mb-6">Recent Activity</h3>

              {analyses.length ? (
                <div className="space-y-6">
                  {analyses.slice(0, 5).map(item => (
                    <div key={item.id} className="flex gap-3">
                      <span className="status-dot mt-2" />
                      <div>
                        <p className="text-sm font-medium">
                          Change detection completed
                        </p>
                        <p className="text-xs text-slate-400 mt-1">
                          {item.site_name || "Unassigned Site"}
                        </p>
                        <p className="text-xs text-emerald-400 mt-1">
                          {item.changed_area_percentage}% detected
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-sm text-slate-500">
                  No recent activity.
                </p>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}

/* ================= LOCATION PICKER ================= */

function LocationPicker({ position, setPosition }) {
  useMapEvents({
    click(e) {
      setPosition({
        latitude: Number(e.latlng.lat.toFixed(6)),
        longitude: Number(e.latlng.lng.toFixed(6))
      });
    }
  });

  return position ? (
    <Marker position={[position.latitude, position.longitude]}>
      <Popup>
        Selected Mining Site<br />
        Latitude: {position.latitude}<br />
        Longitude: {position.longitude}
      </Popup>
    </Marker>
  ) : null;
}

function SiteLocationMap({ position, setPosition }) {
  return (
    <div className="mt-5">
      <label className="text-sm text-slate-300 font-medium">Select Mining Site Location</label>
      <p className="text-xs text-slate-500 mt-2 mb-3">
        Zoom to your mining area, then click on the map to place the site marker.
      </p>
      <div className="h-[350px] rounded-xl overflow-hidden border border-slate-700">
        <MapContainer
          center={position ? [position.latitude, position.longitude] : [23.7957, 86.4304]}
          zoom={position ? 13 : 7}
          scrollWheelZoom
          style={{ height: "100%", width: "100%" }}
        >
          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          <LocationPicker position={position} setPosition={setPosition} />
        </MapContainer>
      </div>
      {position ? (
        <div className="mt-3 p-4 rounded-lg bg-emerald-500/10 border border-emerald-500/30">
          <p className="text-sm text-emerald-400 font-semibold">
            <CheckCircle size={16} className="inline mr-2" />Location selected
          </p>
          <p className="text-xs text-slate-300 mt-2">Latitude: {position.latitude}</p>
          <p className="text-xs text-slate-300 mt-1">Longitude: {position.longitude}</p>
          <button type="button" onClick={() => setPosition(null)} className="text-xs text-red-400 mt-3">
            Remove selected location
          </button>
        </div>
      ) : (
        <p className="text-amber-400 text-xs mt-3">Please click on the map to select the mining site.</p>
      )}
    </div>
  );
}

/* ================= MINING SITES ================= */

function MiningSites({ sites, refresh, canEdit }) {
  const empty = { site_code: "", site_name: "", location: "", description: "" };
  const [form, setForm] = useState(empty);
  const [position, setPosition] = useState(null);
  const [editing, setEditing] = useState(null);
  const [showForm, setShowForm] = useState(false);
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const openEdit = site => {
    setEditing(site);
    setForm({
      site_code: site.site_code,
      site_name: site.site_name,
      location: site.location || "",
      description: site.description || ""
    });
    setPosition(site.latitude != null && site.longitude != null
      ? { latitude: Number(site.latitude), longitude: Number(site.longitude) }
      : null);
    setError("");
    setShowForm(true);
  };

  const openCreate = () => {
    setEditing(null);
    setForm(empty);
    setPosition(null);
    setError("");
    setShowForm(true);
  };

  const submit = async e => {
    e.preventDefault();
    if (!position) {
      setError("Please select the mining site location on the map.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const payload = { ...form, latitude: position.latitude, longitude: position.longitude };
      if (editing) {
        await request(`/sites/${editing.id}`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            site_name: payload.site_name,
            location: payload.location,
            description: payload.description,
            latitude: payload.latitude,
            longitude: payload.longitude
          })
        });
      } else {
        await request("/sites", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });
      }
      setShowForm(false);
      setEditing(null);
      setForm(empty);
      setPosition(null);
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const remove = async site => {
    if (!window.confirm(`Delete ${site.site_name}?`)) return;
    try {
      await request(`/sites/${site.id}`, { method: "DELETE" });
      await refresh();
    } catch (err) {
      setError(err.message);
    }
  };

  const filtered = sites.filter(site =>
    `${site.site_name} ${site.site_code} ${site.location}`.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="page-content p-7 md:p-10 fade-in">
      <div className="flex flex-wrap justify-between gap-4 mb-8">
        <div>
          <h2 className="text-2xl font-bold">Mining Site Management</h2>
          <p className="text-sm text-slate-400 mt-2">Manage registered mining locations and their map coordinates.</p>
        </div>
        {canEdit && <Button onClick={openCreate}><Plus size={18} /> Add Mining Site</Button>}
      </div>

      {error && <p className="text-red-400 mb-5">{error}</p>}

      <Card className="p-4 mb-7 flex items-center gap-3">
        <Search className="text-slate-400" />
        <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search mining sites..." className="bg-transparent w-full outline-none" />
      </Card>

      {showForm && (
        <Card className="p-6 mb-7">
          <div className="flex justify-between mb-6">
            <h3 className="font-semibold text-lg">{editing ? "Edit Mining Site" : "Register New Mining Site"}</h3>
            <button type="button" onClick={() => setShowForm(false)}><X /></button>
          </div>
          <form onSubmit={submit}>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              <div>
                <label className="text-sm text-slate-400">Site Code</label>
                <input required disabled={!!editing} value={form.site_code} onChange={e => setForm({ ...form, site_code: e.target.value })} placeholder="Example: JHARIA_01" className="w-full mt-2 bg-[#0b1720] border border-slate-700 rounded-lg p-3" />
              </div>
              <div>
                <label className="text-sm text-slate-400">Site Name</label>
                <input required value={form.site_name} onChange={e => setForm({ ...form, site_name: e.target.value })} placeholder="Enter mining site name" className="w-full mt-2 bg-[#0b1720] border border-slate-700 rounded-lg p-3" />
              </div>
              <div>
                <label className="text-sm text-slate-400">Location</label>
                <input required value={form.location} onChange={e => setForm({ ...form, location: e.target.value })} placeholder="Example: Jharia, Jharkhand" className="w-full mt-2 bg-[#0b1720] border border-slate-700 rounded-lg p-3" />
              </div>
              <div>
                <label className="text-sm text-slate-400">Description</label>
                <input value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} placeholder="Optional description" className="w-full mt-2 bg-[#0b1720] border border-slate-700 rounded-lg p-3" />
              </div>
            </div>

            <SiteLocationMap position={position} setPosition={setPosition} />

            <div className="mt-6 p-4 rounded-lg bg-cyan-500/10 border border-cyan-500/20">
              <p className="text-sm text-cyan-400 font-semibold">Automatic Area of Interest (AOI)</p>
              <p className="text-xs text-slate-300 mt-2">A 5 km × 5 km monitoring area will be created around the selected point by the backend.</p>
            </div>

            <Button disabled={saving || !position} className="mt-6">
              {saving ? <Loader2 className="animate-spin" /> : <Save />}
              {saving ? "Saving..." : "Save Mining Site"}
            </Button>
          </form>
        </Card>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
        {filtered.map(site => (
          <Card key={site.id} className="p-6">
            <div className="flex justify-between">
              <div className="p-3 bg-emerald-500/10 rounded-xl"><Mountain className="text-emerald-400" /></div>
              <span className="text-xs text-emerald-400">REGISTERED</span>
            </div>
            <h3 className="text-lg font-semibold mt-5">{site.site_name}</h3>
            <p className="text-emerald-400 text-sm mt-2">{site.site_code}</p>
            <p className="text-sm text-slate-400 mt-4 flex gap-2"><MapPin size={16} /> {site.location}</p>
            <p className="text-xs text-slate-500 mt-3">{site.description}</p>
            <div className="mt-4 text-xs text-slate-400">
              {site.latitude != null && site.longitude != null ? <>
                <p>Latitude: {site.latitude}</p><p>Longitude: {site.longitude}</p>
              </> : <p className="text-amber-400">Location coordinates not selected</p>}
            </div>
            {canEdit && <div className="flex gap-3 mt-6 pt-5 border-t border-slate-700">
              <button onClick={() => openEdit(site)} className="flex-1 text-emerald-400 border border-emerald-500/30 rounded-lg py-2"><Pencil size={15} className="inline mr-2" /> Edit</button>
              <button onClick={() => remove(site)} className="flex-1 text-red-400 border border-red-500/30 rounded-lg py-2"><Trash2 size={15} className="inline mr-2" /> Delete</button>
            </div>}
          </Card>
        ))}
      </div>

      {!filtered.length && <p className="text-center text-slate-500 py-10">No mining sites found.</p>}
    </div>
  );
}

/* ================= SATELLITE ANALYSIS ================= */

function SatelliteAnalysis({ sites, refresh }) {
  const [siteId, setSiteId] = useState("");
  const [before, setBefore] = useState(null);
  const [after, setAfter] = useState(null);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (sites.length && !siteId) setSiteId(String(sites[0].id));
  }, [sites, siteId]);

  const upload = (file, setter) => {
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      setError("Please upload a valid image.");
      return;
    }
    if (file.size > 25 * 1024 * 1024) {
      setError("Image must be below 25 MB.");
      return;
    }

    setter({
      file,
      preview: URL.createObjectURL(file),
      name: file.name
    });
    setResult(null);
    setError("");
  };

  const run = async () => {
    if (!before || !after || !siteId) {
      setError("Select a site and upload both satellite images.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);

    try {
      const form = new FormData();
      form.append("before_image", before.file);
      form.append("after_image", after.file);
      form.append("site_id", siteId);

      setResult(await request("/analyze", { method: "POST", body: form }));
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const uploadBox = (title, file, setter) => (
    <Card className="p-5">
      <h3 className="font-semibold mb-4">{title}</h3>
      <label className="h-64 border-2 border-dashed border-slate-700 rounded-xl flex items-center justify-center overflow-hidden cursor-pointer">
        {file ? (
          <img src={file.preview} className="w-full h-full object-contain" />
        ) : (
          <div className="text-center">
            <ImagePlus size={40} className="mx-auto text-emerald-400 mb-4" />
            <p>Upload Satellite Image</p>
            <p className="text-xs text-slate-500 mt-2">JPG / PNG</p>
          </div>
        )}
        <input
          type="file"
          accept="image/*"
          className="hidden"
          onChange={e => upload(e.target.files[0], setter)}
        />
      </label>
      {file && (
        <button
          onClick={() => setter(null)}
          className="text-red-400 text-xs mt-3"
        >
          Remove image
        </button>
      )}
    </Card>
  );

  return (
    <div className="page-content p-7 md:p-10 fade-in">
      <h2 className="text-2xl font-bold">Satellite Analysis</h2>
      <p className="text-sm text-slate-400 mt-4 mb-8">
        AI-powered mining land change detection using Siamese U-Net.
      </p>

      <Card className="p-6 mb-7">
        <label className="block text-sm mb-3">Select Mining Site</label>
        <select
          value={siteId}
          onChange={e => setSiteId(e.target.value)}
          className="w-full md:w-96 bg-[#0b1720] border border-slate-700 rounded-lg p-3"
        >
          <option value="">Select Site</option>
          {sites.map(site => (
            <option key={site.id} value={site.id}>
              {site.site_name}
            </option>
          ))}
        </select>
      </Card>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {uploadBox("Before Satellite Image", before, setBefore)}
        {uploadBox("After Satellite Image", after, setAfter)}
      </div>

      <Card className="p-7">
        <div className="flex flex-wrap justify-between items-center gap-5">
          <div>
            <h3 className="font-semibold text-lg">Run AI Change Detection</h3>
            <p className="text-xs text-slate-400 mt-2">
              Process both images using the trained Siamese U-Net model.
            </p>
          </div>
          <Button onClick={run} disabled={loading || !sites.length}>
            {loading ? <Loader2 className="animate-spin" /> : <Play />}
            {loading ? "Processing..." : "Run Analysis"}
          </Button>
        </div>

        {error && <p className="text-red-400 mt-5">{error}</p>}
        {loading && (
          <p className="text-emerald-400 mt-5">
            Model is processing images. Please wait...
          </p>
        )}
      </Card>

      {result && (
        <div className="space-y-6">
          <Card className="p-5 mb-7">
            <h3 className="text-emerald-400 font-semibold flex gap-3">
              <CheckCircle /> Change Detection Completed
            </h3>
          </Card>

          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-6">
            <StatCard
              title="Changed Area"
              value={`${result.metrics.changed_area_percentage}%`}
              subtitle="Predicted changed pixels"
              icon={Activity}
            />
            <StatCard
              title="Changed Pixels"
              value={Number(result.metrics.changed_pixels).toLocaleString()}
              subtitle="Pixels classified as changed"
              icon={ScanLine}
            />
            <StatCard
              title="Total Pixels"
              value={Number(result.metrics.total_pixels).toLocaleString()}
              subtitle="Pixels analysed"
              icon={ImagePlus}
            />
            <StatCard
              title="Threshold"
              value={Number(result.threshold).toFixed(2)}
              subtitle="Model decision threshold"
              icon={BarChart3}
            />
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 mt-7">
            {[
              ["Predicted Binary Mask", result.results.mask_url],
              ["Change Detection Overlay", result.results.overlay_url]
            ].map(([title, url]) => (
              <Card key={title} className="p-5">
                <h3 className="font-semibold mb-4">{title}</h3>
                <ApiImage
                  url={url}
                  alt={title}
                  className="w-full h-72 object-contain bg-[#08151c] rounded-xl"
                />
              </Card>
            ))}
          </div>

          <Card className="p-5 mt-7">
            <p className="text-amber-400 font-semibold">Interpretation Note</p>
            <p className="text-sm text-slate-400 mt-2">
              Detected changes are model predictions. They should be reviewed
              before drawing conclusions about mining expansion or environmental damage.
            </p>
          </Card>
        </div>
      )}
    </div>
  );
}

/* ================= ENVIRONMENTAL MONITORING ================= */

function EnvironmentalMonitoring({ sites, canEdit }) {
  const today = new Date().toISOString().slice(0, 10);
  const [siteId, setSiteId] = useState("");
  const [form, setForm] = useState({
    before_start: "2020-01-01",
    before_end: "2020-12-31",
    after_start: "2025-01-01",
    after_end: today,
    max_cloud_coverage: 20
  });
  const [data, setData] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (sites.length && !siteId) {
      const firstMapped = sites.find(site => site.latitude != null && site.longitude != null);
      if (firstMapped) setSiteId(String(firstMapped.id));
    }
  }, [sites, siteId]);

  const selectedSite = sites.find(site => String(site.id) === String(siteId));

  const loadHistory = async id => {
    if (!id) { setHistory([]); return; }
    setHistoryLoading(true);
    try {
      const result = await request(`/environmental/analyses?site_id=${id}`);
      setHistory(Array.isArray(result) ? result : result.analyses || []);
    } catch (err) {
      console.error("Environmental history error:", err);
    } finally {
      setHistoryLoading(false);
    }
  };

  useEffect(() => {
    if (siteId) loadHistory(siteId);
    else setHistory([]);
    setData(null);
    setError("");
  }, [siteId]);

  const updateField = (key, value) => setForm(previous => ({ ...previous, [key]: value }));

  const runAnalysis = async () => {
    if (!siteId) { setError("Please select a mining site."); return; }
    if (selectedSite?.latitude == null || selectedSite?.longitude == null) {
      setError("This site has no coordinates. Edit the site and select its location on the map first.");
      return;
    }
    if (form.before_start > form.before_end || form.after_start > form.after_end) {
      setError("Please select valid date ranges."); return;
    }
    if (form.before_end >= form.after_start) {
      setError("After period must be later than before period."); return;
    }
    setLoading(true); setError(""); setData(null);
    try {
      const result = await request("/environmental/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          site_id: Number(siteId),
          before_start: form.before_start,
          before_end: form.before_end,
          after_start: form.after_start,
          after_end: form.after_end,
          max_cloud_coverage: Number(form.max_cloud_coverage)
        })
      });
      setData(result.analysis || result);
      await loadHistory(siteId);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const metrics = data ? [
    { title: "Mean NDVI Change", value: Number(data.mean_ndvi_change).toFixed(4), subtitle: "Vegetation index difference", icon: Activity },
    { title: "Mean NDWI Change", value: Number(data.mean_ndwi_change).toFixed(4), subtitle: "Water index difference", icon: Globe },
    { title: "Common Valid Coverage", value: `${data.common_valid_coverage_percent}%`, subtitle: "Pixels valid in both images", icon: Satellite },
    { title: "NDVI Decrease", value: `${data.ndvi_decrease_over_0_10_percent}%`, subtitle: "Pixels with decrease > 0.10", icon: AlertTriangle }
  ] : [];

  return (
    <div className="page-content p-7 md:p-10 fade-in">
      <div className="mb-8">
        <h2 className="text-2xl font-bold">Environmental Monitoring</h2>
        <p className="text-sm text-slate-400 mt-2">Compare Sentinel-2 satellite imagery for registered mining sites.</p>
      </div>

      <Card className="p-6 mb-7">
        <h3 className="text-lg font-semibold mb-6">Configure Satellite Analysis</h3>
        <div className="mb-6">
          <label className="text-sm text-slate-400">Select Mining Site</label>
          <select value={siteId} onChange={e => setSiteId(e.target.value)} className="w-full mt-2 bg-[#0b1720] border border-slate-700 rounded-lg p-3">
            <option value="">Select Mining Site</option>
            {sites.map(site => <option key={site.id} value={site.id}>{site.site_name} — {site.location}</option>)}
          </select>
          {selectedSite && <div className="mt-3 text-xs text-slate-400">
            <p>Coordinates: {selectedSite.latitude ?? "Not selected"}, {selectedSite.longitude ?? "Not selected"}</p>
            <p className="text-emerald-400 mt-1">Monitoring AOI: Approx. 5 km × 5 km</p>
          </div>}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="p-5 rounded-xl bg-[#0b1720] border border-slate-700">
            <h4 className="font-semibold text-emerald-400 mb-4">Before Period</h4>
            <label className="text-xs text-slate-400">Start Date</label>
            <input type="date" value={form.before_start} onChange={e => updateField("before_start", e.target.value)} className="w-full mt-2 mb-4 bg-[#111c2e] border border-slate-700 rounded-lg p-3" />
            <label className="text-xs text-slate-400">End Date</label>
            <input type="date" value={form.before_end} onChange={e => updateField("before_end", e.target.value)} className="w-full mt-2 bg-[#111c2e] border border-slate-700 rounded-lg p-3" />
          </div>
          <div className="p-5 rounded-xl bg-[#0b1720] border border-slate-700">
            <h4 className="font-semibold text-cyan-400 mb-4">After Period</h4>
            <label className="text-xs text-slate-400">Start Date</label>
            <input type="date" value={form.after_start} onChange={e => updateField("after_start", e.target.value)} className="w-full mt-2 mb-4 bg-[#111c2e] border border-slate-700 rounded-lg p-3" />
            <label className="text-xs text-slate-400">End Date</label>
            <input type="date" value={form.after_end} onChange={e => updateField("after_end", e.target.value)} className="w-full mt-2 bg-[#111c2e] border border-slate-700 rounded-lg p-3" />
          </div>
        </div>

        <div className="mt-6">
          <label className="text-sm text-slate-400">Maximum Cloud Coverage: {form.max_cloud_coverage}%</label>
          <input type="range" min="0" max="100" step="5" value={form.max_cloud_coverage} onChange={e => updateField("max_cloud_coverage", e.target.value)} className="w-full mt-3 accent-emerald-400" />
          <p className="text-xs text-slate-500 mt-2">Lower cloud coverage may improve image quality, but can reduce suitable image availability.</p>
        </div>

        {error && <div className="mt-5 p-4 rounded-lg bg-red-500/10 border border-red-500/30"><p className="text-sm text-red-400">{error}</p></div>}

        <div className="mt-7">
          <Button onClick={runAnalysis} disabled={loading || !siteId || !canEdit}>
            {loading ? <Loader2 className="animate-spin" /> : <Play />}
            {loading ? "Fetching & Processing Satellite Data..." : "Run Environmental Analysis"}
          </Button>
        </div>
        {!canEdit && <p className="text-xs text-slate-400 mt-4">Your account can view past results but not run new analyses.</p>}
        {loading && <p className="text-xs text-slate-400 mt-4">Copernicus is fetching satellite imagery. Processing may take some time.</p>}
      </Card>

      {data && (
        <div className="space-y-7">
          <Card className="p-5 border border-emerald-500/30">
            <h3 className="font-semibold text-emerald-400 flex gap-2"><CheckCircle /> Environmental Analysis Completed</h3>
            <p className="text-sm text-slate-400 mt-3">Site: {data.site_name || selectedSite?.site_name}</p>
            <p className="text-xs text-slate-500 mt-1">Analysis ID: {data.analysis_id || data.id || "N/A"}</p>
          </Card>

          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-5">
            {metrics.map(item => <StatCard key={item.title} title={item.title} value={item.value} subtitle={item.subtitle} icon={item.icon} />)}
          </div>

          <Card className="p-6">
            <h3 className="font-semibold text-lg mb-5">Satellite Data Quality</h3>
            {[["Before Valid Coverage", data.valid_before_percent], ["After Valid Coverage", data.valid_after_percent], ["Common Valid Coverage", data.common_valid_coverage_percent]].map(([label, value]) => (
              <div key={label} className="mb-5">
                <div className="flex justify-between text-sm mb-2"><span>{label}</span><span className="text-emerald-400">{value}%</span></div>
                <div className="h-2 bg-slate-800 rounded-full overflow-hidden"><div className="h-full bg-emerald-400" style={{ width: `${Math.max(0, Math.min(100, Number(value)))}%` }} /></div>
              </div>
            ))}
          </Card>

          <div>
            <h3 className="text-xl font-semibold mb-5">Satellite Change Detection Maps</h3>
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
              {[["NDVI Change Map", data.ndvi_map], ["NDWI Change Map", data.ndwi_map]].map(([title, url]) => (
                <Card key={title} className="p-5">
                  <h3 className="font-semibold mb-4">{title}</h3>
                  <ApiImage url={url} alt={title} className="w-full h-80 object-contain bg-white rounded-xl" />
                </Card>
              ))}
            </div>
          </div>

          <Card className="p-6 border border-amber-500/30">
            <div className="flex gap-3">
              <AlertTriangle className="text-amber-400 shrink-0" />
              <div>
                <h3 className="font-semibold text-amber-400">Environmental Interpretation Warning</h3>
                <p className="text-sm text-slate-300 mt-3 leading-6">{data.warning || "Review image quality and field conditions before drawing conclusions."}</p>
                <p className="text-xs text-slate-500 mt-3">NDVI and NDWI are remote-sensing indicators. They do not independently confirm environmental damage or regulatory non-compliance.</p>
              </div>
            </div>
          </Card>
        </div>
      )}

      <Card className="p-6 mt-8 overflow-x-auto">
        <div className="flex justify-between items-center mb-5">
          <h3 className="text-lg font-semibold">Environmental Analysis History</h3>
          {historyLoading && <Loader2 className="animate-spin text-emerald-400" />}
        </div>
        <table className="w-full text-sm">
          <thead><tr><th>Analysis ID</th><th>Site</th><th>NDVI Change</th><th>NDWI Change</th><th>Coverage</th><th>Date</th></tr></thead>
          <tbody>
            {history.map((item, index) => (
              <tr key={item.id || item.analysis_id || index} className="border-t border-slate-800">
                <td>{item.id || item.analysis_id || "N/A"}</td>
                <td>{item.site_name || selectedSite?.site_name || "N/A"}</td>
                <td className="text-emerald-400">{item.mean_ndvi_change ?? "N/A"}</td>
                <td>{item.mean_ndwi_change ?? "N/A"}</td>
                <td>{item.common_valid_coverage_percent != null ? `${item.common_valid_coverage_percent}%` : "N/A"}</td>
                <td>{dateFormat(item.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!history.length && !historyLoading && <p className="text-center text-slate-500 py-7">No environmental analyses found for this site.</p>}
      </Card>
    </div>
  );
}

/* ================= INTERACTIVE MAP ================= */

function MapAutoFit({ locations }) {
  const map = useMap();

  useEffect(() => {
    if (locations.length) {
      const bounds = locations.map(s => [s.lat, s.lng]);
      map.fitBounds(bounds, { padding: [40, 40], maxZoom: 8 });
    }
  }, [locations, map]);

  return null;
}

function createIcon(color) {
  return L.divIcon({
    className: "",
    html: `<div style="
      width:17px;height:17px;
      background:${color};
      border:3px solid white;
      border-radius:50%;
      box-shadow:0 0 14px ${color};
    "></div>`,
    iconSize: [17, 17],
    iconAnchor: [8, 8]
  });
}

function MiningMap({ sites, analyses, alerts }) {
  const locations = sites
    .map(site => ({
      ...site,
      lat: Number(site.latitude),
      lng: Number(site.longitude)
    }))
    .filter(s =>
      Number.isFinite(s.lat) &&
      Number.isFinite(s.lng) &&
      s.lat !== 0 &&
      s.lng !== 0 &&
      Math.abs(s.lat) <= 90 &&
      Math.abs(s.lng) <= 180
    );

  const [selected, setSelected] = useState("all");

  const visible = selected === "all"
    ? locations
    : locations.filter(s => String(s.id) === selected);

  const status = site => {
    const open = alerts.filter(a =>
      Number(a.site_id) === Number(site.id) &&
      String(a.status).toLowerCase() === "open"
    );

    if (open.some(a => String(a.severity).toLowerCase() === "high"))
      return ["High Risk", "#ef4444"];

    if (open.length) return ["Requires Review", "#f97316"];

    const count = analyses.filter(a =>
      Number(a.site_id) === Number(site.id)
    ).length;

    return count ? ["Analysed", "#22c55e"] : ["Not Analysed", "#06b6d4"];
  };

  return (
    <div className="page-content p-7 md:p-10 fade-in">
      <h2 className="text-2xl font-bold">Interactive Mining Map</h2>
      <p className="text-sm text-slate-400 mt-2 mb-8">
        Explore registered mining sites and their monitoring status.
      </p>

      <Card className="p-5">
        <div className="flex flex-wrap justify-between gap-4 mb-5">
          <div>
            <h3 className="font-semibold">Mining Locations</h3>
            <p className="text-xs text-slate-500 mt-1">
              {visible.length} mapped / {sites.length} sites
            </p>
          </div>
          <select
            value={selected}
            onChange={e => setSelected(e.target.value)}
            className="bg-[#0b1720] border border-slate-700 rounded-lg p-3"
          >
            <option value="all">All mapped sites</option>
            {sites.map(s => (
              <option key={s.id} value={s.id}>{s.site_name}</option>
            ))}
          </select>
        </div>

        <div className="h-[520px] overflow-hidden rounded-xl">
          <MapContainer
            center={[20.5937, 78.9629]}
            zoom={5}
            scrollWheelZoom
            style={{ height: "100%", width: "100%" }}
          >
            <TileLayer
              attribution="&copy; OpenStreetMap contributors"
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            <MapAutoFit locations={visible} />

            {visible.map(site => {
              const [label, color] = status(site);
              const siteAnalyses = analyses.filter(a =>
                Number(a.site_id) === Number(site.id)
              );

              return (
                <Marker
                  key={site.id}
                  position={[site.lat, site.lng]}
                  icon={createIcon(color)}
                >
                  <Popup>
                    <strong>{site.site_name}</strong>
                    <p>Code: {site.site_code}</p>
                    <p>Location: {site.location}</p>
                    <p>Analyses: {siteAnalyses.length}</p>
                    <p style={{ color }}>Status: {label}</p>
                  </Popup>
                </Marker>
              );
            })}
          </MapContainer>
        </div>

        {!visible.length && (
          <p className="text-amber-400 mt-5 text-sm">
            No valid coordinates available. Add verified site coordinates
            to display locations on the map.
          </p>
        )}
      </Card>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mt-6">
        {[
          ["#06b6d4", "Not Analysed"],
          ["#22c55e", "Analysed"],
          ["#f97316", "Requires Review"],
          ["#ef4444", "High Risk"]
        ].map(([color, label]) => (
          <Card key={label} className="p-4 flex gap-3 items-center">
            <span className="w-3 h-3 rounded-full" style={{ background: color }} />
            <span className="text-xs text-slate-300">{label}</span>
          </Card>
        ))}
      </div>
    </div>
  );
}

/* ================= ALERTS ================= */

function Alerts({ alerts, refresh, canEdit }) {
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState("");

  const changeStatus = async alert => {
    setBusy(alert.id);
    setError("");

    try {
      await request(`/alerts/${alert.id}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          status: String(alert.status).toLowerCase() === "open"
            ? "Resolved"
            : "Open"
        })
      });
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="page-content p-7 md:p-10 fade-in">
      <h2 className="text-2xl font-bold">Environmental Alerts</h2>
      <p className="text-sm text-slate-400 mt-2 mb-8">
        Monitor and manage environmental change alerts.
      </p>

      {error && <p className="text-red-400 mb-5">{error}</p>}

      <div className="space-y-5">
        {alerts.map(alert => {
          const open = String(alert.status).toLowerCase() === "open";
          const high = String(alert.severity).toLowerCase() === "high";

          return (
            <Card key={alert.id} className="p-6">
              <div className="flex flex-wrap justify-between gap-5">
                <div className="flex gap-4">
                  <div className={`p-3 rounded-xl h-fit ${high ? "bg-red-500/10" : "bg-amber-500/10"
                    }`}>
                    <AlertTriangle
                      className={high ? "text-red-400" : "text-amber-400"}
                    />
                  </div>

                  <div>
                    <div className="flex gap-3 items-center flex-wrap">
                      <h3 className="font-semibold">
                        {alert.severity} Severity Alert
                      </h3>
                      <span className={`text-xs px-3 py-1 rounded-full ${open
                        ? "bg-amber-500/10 text-amber-400"
                        : "bg-emerald-500/10 text-emerald-400"
                        }`}>
                        {alert.status}
                      </span>
                    </div>

                    <p className="text-sm text-slate-400 mt-3">
                      {alert.message}
                    </p>
                    <p className="text-xs text-slate-500 mt-3">
                      Site: {alert.site_name || "Unassigned"}
                    </p>
                    <p className="text-xs text-slate-500 mt-2">
                      Detected change: {alert.changed_area_percentage ?? "N/A"}%
                    </p>
                    <p className="text-xs text-slate-500 mt-2">
                      {dateFormat(alert.created_at)}
                    </p>
                  </div>
                </div>

                {canEdit && <button
                  onClick={() => changeStatus(alert)}
                  disabled={busy === alert.id}
                  className="text-sm text-emerald-400 border border-emerald-500/30 rounded-lg px-4 py-3 h-fit"
                >
                  {busy === alert.id
                    ? "Updating..."
                    : open ? "Resolve Alert" : "Reopen Alert"}
                </button>}
              </div>
            </Card>
          );
        })}
      </div>

      {!alerts.length && (
        <Card className="p-12 text-center">
          <CheckCircle className="mx-auto text-emerald-400 mb-4" size={40} />
          <h3 className="font-semibold">No Environmental Alerts</h3>
          <p className="text-sm text-slate-500 mt-2">
            No alerts available for review.
          </p>
        </Card>
      )}
    </div>
  );
}

/* ================= HISTORY ================= */

function History({ analyses }) {
  return (
    <div className="page-content p-7 md:p-10 fade-in">
      <h2 className="text-2xl font-bold">Change Detection History</h2>
      <p className="text-sm text-slate-400 mt-2 mb-8">
        All completed satellite image analyses.
      </p>

      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th>Site</th>
              <th>Model</th>
              <th>Detected Change</th>
              <th>Image Size</th>
              <th>Date</th>
            </tr>
          </thead>
          <tbody>
            {analyses.map(item => (
              <tr key={item.id} className="border-t border-slate-800">
                <td>{item.site_name || "Unassigned"}</td>
                <td className="text-emerald-400">{item.model_name}</td>
                <td>{item.changed_area_percentage}%</td>
                <td>{item.image_width} × {item.image_height}</td>
                <td>{dateFormat(item.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!analyses.length && (
          <p className="text-center text-slate-500 p-8">
            No analysis records available.
          </p>
        )}
      </Card>
    </div>
  );
}

/* ================= ANALYTICS ================= */

function Analytics({ analyses, sites }) {
  const average = analyses.length
    ? analyses.reduce((s, a) => s + Number(a.changed_area_percentage || 0), 0) / analyses.length
    : 0;

  const highest = Math.max(
    0,
    ...analyses.map(a => Number(a.changed_area_percentage || 0))
  );

  const siteData = sites.map(site => {
    const records = analyses.filter(a => Number(a.site_id) === Number(site.id));
    const avg = records.length
      ? records.reduce((s, a) => s + Number(a.changed_area_percentage || 0), 0) / records.length
      : 0;

    return {
      name: site.site_name,
      analyses: records.length,
      change: Number(avg.toFixed(2))
    };
  });

  return (
    <div className="page-content p-7 md:p-10 fade-in">
      <h2 className="text-2xl font-bold">Analytics & Insights</h2>
      <p className="text-sm text-slate-400 mt-2 mb-8">
        Statistical overview of mining activity.
      </p>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
        <StatCard title="Total Analyses" value={analyses.length} subtitle="Completed records" icon={Satellite} />
        <StatCard title="Average Change" value={`${average.toFixed(2)}%`} subtitle="Across all analyses" icon={Activity} />
        <StatCard title="Highest Change" value={`${highest.toFixed(2)}%`} subtitle="Highest predicted change" icon={BarChart3} />
      </div>

      <Card className="p-6 mb-8">
        <h3 className="font-semibold mb-6">Site-wise Analysis Comparison</h3>
        <div className="h-80">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={siteData}>
              <CartesianGrid stroke="#263b43" strokeDasharray="3 3" />
              <XAxis dataKey="name" stroke="#91a5b2" />
              <YAxis stroke="#91a5b2" />
              <Tooltip />
              <Bar dataKey="change" fill="#10d99a" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <ChangeChart analyses={analyses} />

      <Card className="p-6 mt-8 overflow-x-auto">
        <h3 className="font-semibold text-lg mb-5">Site-wise Summary</h3>
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th>Mining Site</th>
              <th>Analyses</th>
              <th>Average Change</th>
            </tr>
          </thead>
          <tbody>
            {siteData.map(site => (
              <tr key={site.name} className="border-t border-slate-800">
                <td>{site.name}</td>
                <td>{site.analyses}</td>
                <td className="text-emerald-400">{site.change}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

/* ================= REPORTS ================= */

function Reports({ analyses }) {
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

  const filtered = analyses.filter(a =>
    `${a.site_name} ${a.site_code} ${a.id}`
      .toLowerCase().includes(search.toLowerCase())
  );

  const average = analyses.length
    ? analyses.reduce((s, a) => s + Number(a.changed_area_percentage || 0), 0) / analyses.length
    : 0;

  const covered = new Set(analyses.map(a => a.site_id)).size;

  return (
    <div className="page-content p-7 md:p-10 fade-in">
      <h2 className="text-2xl font-bold">Analysis Reports</h2>
      <p className="text-sm text-slate-400 mt-2 mb-8">
        Generate and download mining analysis PDF reports.
      </p>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
        <StatCard title="Total Reports" value={analyses.length} subtitle="Available reports" icon={FileText} />
        <StatCard title="Average Change" value={`${average.toFixed(2)}%`} subtitle="Predicted pixel change" icon={Activity} />
        <StatCard title="Sites Covered" value={covered} subtitle="Sites analysed" icon={Mountain} />
      </div>

      {error && <p className="text-red-400 mb-5">{error}</p>}

      <Card className="overflow-hidden">
        <div className="p-6 border-b border-slate-700">
          <h3 className="font-semibold text-lg">Generated Reports</h3>
          <div className="flex gap-3 items-center mt-5">
            <Search className="text-slate-400" />
            <input
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="Search reports..."
              className="bg-transparent outline-none w-full"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr>
                <th>Analysis ID</th>
                <th>Mining Site</th>
                <th>Detected Change</th>
                <th>Date</th>
                <th>Report</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map(item => (
                <tr key={item.id} className="border-t border-slate-800">
                  <td className="text-emerald-400">#{item.id}</td>
                  <td>{item.site_name || "Unassigned"}</td>
                  <td>{item.changed_area_percentage}%</td>
                  <td>{dateFormat(item.created_at)}</td>
                  <td>
                    <button
                      onClick={() => download(item.id)}
                      disabled={busy === item.id}
                      className="text-emerald-400 flex gap-2 items-center"
                    >
                      {busy === item.id
                        ? <Loader2 size={16} className="animate-spin" />
                        : <Download size={16} />}
                      Download PDF
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {!filtered.length && (
          <p className="text-center text-slate-500 p-8">
            No reports available.
          </p>
        )}
      </Card>
    </div>
  );
}

/* ================= MAIN APPLICATION ================= */

// Shows the login page until the server confirms who is logged in.
export default function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(() => Boolean(getToken()));
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    setLoggedOutHandler(() => setUser(null));
    if (!checking) return;

    let timer;
    let active = true;
    const check = async () => {
      try {
        const current = await request("/auth/me");
        if (active) setUser(current);
      } catch (err) {
        // Keep the saved login while the server is unreachable or restarting.
        if (active && err.status !== 401) {
          setOffline(true);
          timer = setTimeout(check, 5000);
          return;
        }
      }
      if (active) setChecking(false);
    };
    check();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [checking]);

  if (checking) {
    return (
      <p className="min-h-screen flex items-center justify-center p-5 text-center text-slate-400">
        {offline ? "Cannot reach the server. Trying again..." : "Loading..."}
      </p>
    );
  }
  return user ? <Dashboard user={user} /> : <Login onLogin={setUser} />;
}

function Dashboard({ user }) {
  const canEdit = user.role === "admin";
  const [active, setActive] = useState("Overview");
  const [stats, setStats] = useState({});
  const [sites, setSites] = useState([]);
  const [analyses, setAnalyses] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [online, setOnline] = useState(false);
  const [mobileMenu, setMobileMenu] = useState(false);
  const [notificationOpen, setNotificationOpen] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const [s, a, al, st] = await Promise.all([
        request("/dashboard/stats"),
        request("/analyses"),
        request("/alerts"),
        request("/sites")
      ]);

      setStats(s);
      setAnalyses(Array.isArray(a) ? a : a.analyses || []);
      setAlerts(Array.isArray(al) ? al : al.alerts || []);
      setSites(Array.isArray(st) ? st : st.sites || []);
      setOnline(true);
    } catch (err) {
      console.error("Dashboard refresh failed:", err);
      setOnline(false);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 30000);
    return () => clearInterval(timer);
  }, [refresh]);

  const navigate = name => {
    setActive(name);
    setMobileMenu(false);
  };

  const pageContent = () => {
    switch (active) {
      case "Overview":
        return (
          <Overview
            stats={stats}
            analyses={analyses}
            loading={loading}
            refresh={refresh} canEdit={canEdit}
            goAnalysis={() => navigate("Satellite Analysis")}
          />
        );

      case "Satellite Analysis":
        return <SatelliteAnalysis sites={sites} refresh={refresh} />;

      case "Mining Sites":
        return <MiningSites sites={sites} refresh={refresh} canEdit={canEdit} />;

      case "Interactive Map":
        return <MiningMap sites={sites} analyses={analyses} alerts={alerts} />;

      case "Environmental Alerts":
        return <Alerts alerts={alerts} refresh={refresh} canEdit={canEdit} />;

      case "Change Detection":
        return <History analyses={analyses} />;

      case "Environmental Monitoring":
        return <EnvironmentalMonitoring sites={sites} canEdit={canEdit} />;

      case "Analytics":
        return <Analytics analyses={analyses} sites={sites} />;

      case "Reports":
        return <Reports analyses={analyses} />;

      default:
        return <Overview
          stats={stats}
          analyses={analyses}
          loading={loading}
          refresh={refresh} canEdit={canEdit}
          goAnalysis={() => navigate("Satellite Analysis")}
        />;
    }
  };

  return (
    <div className="min-h-screen flex">

      {/* MOBILE OVERLAY */}
      {mobileMenu && (
        <div
          className="fixed inset-0 bg-black/70 z-40 lg:hidden"
          onClick={() => setMobileMenu(false)}
        />
      )}

      {/* SIDEBAR */}
      <aside className={`
          app-sidebar
          fixed lg:sticky top-0 left-0 z-50
          h-screen w-[270px] shrink-0
          flex flex-col
          bg-[#07131c] border-r border-emerald-900/30
          transition-transform duration-300
          ${mobileMenu ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}
          `}>


        <div className="p-7 border-b border-slate-800/70">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-xl bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center">
              <Mountain className="text-emerald-400" size={25} />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight">
                MineWatch <span className="text-emerald-400">AI</span>
              </h1>
              <p className="text-[10px] text-slate-500 tracking-[2px] mt-1">
                MINING INTELLIGENCE
              </p>
            </div>
          </div>
        </div>

        <div className="px-6 pt-8 pb-3">
          <p className="text-[10px] font-semibold tracking-[2px] text-slate-500">
            WORKSPACE
          </p>
        </div>

        <nav className="px-4 flex-1 overflow-y-auto">
          {navigation.filter(item => canEdit || item.name !== "Satellite Analysis").map(item => {
            const Icon = item.icon;
            const selected = active === item.name;

            return (
              <button
                key={item.name}
                onClick={() => navigate(item.name)}
                className={`
                  w-full flex items-center gap-3 px-4 py-3.5 mb-2
                  rounded-xl text-sm transition-all
                  ${selected
                    ? "bg-emerald-500/10 border border-emerald-500/30 text-emerald-400"
                    : "text-slate-400 hover:bg-emerald-500/5 hover:text-white border border-transparent"}
                `}
              >
                <Icon size={19} />
                <span className="flex-1 text-left">{item.name}</span>
                {selected && <ChevronRight size={16} />}
                {item.name === "Environmental Alerts" && alerts.filter(a =>
                  String(a.status).toLowerCase() === "open"
                ).length > 0 && (
                    <span className="text-[10px] bg-red-500/15 text-red-400 px-2 py-1 rounded-full">
                      {alerts.filter(a => String(a.status).toLowerCase() === "open").length}
                    </span>
                  )}
              </button>
            );
          })}
        </nav>

        <div className="p-5 border-t border-slate-800/70">
          <div className="glass-panel p-4">
            <div className="flex items-center gap-2">
              <span className={`status-dot ${online ? "" : "offline"}`} />
              <span className="text-xs text-slate-300">
                {online ? "System Connected" : "Backend Offline"}
              </span>
            </div>
            <p className="text-[10px] text-slate-500 mt-2">
              MineWatch AI · Version 3.0
            </p>
          </div>
        </div>
      </aside>

      {/* MAIN CONTENT */}
      <main className="flex-1 min-w-0">

        {/* TOPBAR */}
        <header className="min-h-[82px] px-6 md:px-10 py-4 flex items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <button
              onClick={() => setMobileMenu(true)}
              className="lg:hidden text-slate-300"
            >
              <Menu size={23} />
            </button>

            <div>
              <h2 className="font-semibold text-lg">{active}</h2>
              <p className="text-xs text-slate-500 mt-1">
                MineWatch AI / {active}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-4">
            <div className="hidden sm:flex items-center gap-2 text-xs text-slate-400">
              <span className={`status-dot ${online ? "" : "offline"}`} />
              {online ? "Live System" : "Disconnected"}
            </div>

            <div className="relative">
              <button
                onClick={() => setNotificationOpen(!notificationOpen)}
                className="relative glass-panel p-3"
              >
                <Bell size={19} className="text-slate-300" />
                {alerts.filter(a => String(a.status).toLowerCase() === "open").length > 0 && (
                  <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-red-500 text-[9px] flex items-center justify-center">
                    {alerts.filter(a => String(a.status).toLowerCase() === "open").length}
                  </span>
                )}
              </button>

              {notificationOpen && (
                <div className="absolute right-0 top-14 w-72 glass-panel p-4 z-50">
                  <h3 className="font-semibold mb-3">Notifications</h3>
                  {alerts.filter(a => String(a.status).toLowerCase() === "open").slice(0, 5).map(a => (
                    <button
                      key={a.id}
                      onClick={() => {
                        navigate("Environmental Alerts");
                        setNotificationOpen(false);
                      }}
                      className="block text-left w-full py-3 border-t border-slate-700"
                    >
                      <p className="text-sm">{a.severity} Alert</p>
                      <p className="text-xs text-slate-400 mt-1">
                        {a.site_name || "Mining Site"}
                      </p>
                    </button>
                  ))}
                  {!alerts.some(a => String(a.status).toLowerCase() === "open") && (
                    <p className="text-xs text-slate-500">
                      No new notifications.
                    </p>
                  )}
                </div>
              )}
            </div>

            <div className="flex items-center gap-3 sm:border-l border-slate-700 sm:pl-5">
              <div className="hidden sm:flex w-9 h-9 rounded-full bg-emerald-500/15 items-center justify-center">
                <Activity className="text-emerald-400" size={19} />
              </div>
              <div className="hidden sm:block">
                <p className="text-sm font-medium">{user.username}</p>
                <p className="text-[10px] text-slate-500">{canEdit ? "Administrator" : "View only"}</p>
              </div>
              <button onClick={logout} title="Log out" aria-label="Log out" className="glass-panel p-3">
                <LogOut size={19} className="text-slate-300" />
              </button>
            </div>
          </div>
        </header>

        {/* PAGE */}
        <div key={active} className="fade-in">
          {pageContent()}
        </div>

        <footer className="px-7 md:px-10 py-6 border-t border-slate-800/60 text-xs text-slate-500 flex flex-wrap justify-between gap-3">
          <span>© 2026 MineWatch AI. Mining Intelligence Platform.</span>
          <span>AI-Powered Satellite Monitoring</span>
        </footer>
      </main>
    </div>
  );
}