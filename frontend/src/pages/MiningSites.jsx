import { useState } from "react";
import { MapContainer, Marker, useMapEvents } from "react-leaflet";
import { CheckCircle, Loader2, MapPin, Mountain, Pencil, Plus, Save, Search, Trash2, X } from "lucide-react";
import { request } from "../api";
import { BaseTiles } from "../components/mapParts";
import { Button, Card, Empty, ErrorNote, Field, PageHeader, SecondaryButton } from "../components/ui";
import { inputClass } from "../components/helpers";
import { dotIcon } from "../components/mapIcon";

const EMPTY = { site_code: "", site_name: "", location: "", description: "" };
const pickedIcon = dotIcon("#10d99a");

function ClickToPlace({ position, setPosition }) {
  useMapEvents({
    click(e) {
      setPosition({
        latitude: Number(e.latlng.lat.toFixed(6)),
        longitude: Number(e.latlng.lng.toFixed(6)),
      });
    },
  });
  return position ? <Marker position={[position.latitude, position.longitude]} icon={pickedIcon} /> : null;
}

function LocationPicker({ position, setPosition }) {
  return (
    <div>
      <p className="text-sm text-slate-300 font-medium">Site location</p>
      <p className="text-xs text-slate-500 mt-1 mb-3">
        Zoom to the mine, then tap the map to place the marker. MineWatch monitors a 5 km × 5 km area around it.
      </p>
      <div className="h-72 sm:h-96 rounded-xl overflow-hidden border border-slate-700">
        <MapContainer
          center={position ? [position.latitude, position.longitude] : [23.7957, 86.4304]}
          zoom={position ? 13 : 6}
          scrollWheelZoom
          className="h-full w-full"
        >
          <BaseTiles />
          <ClickToPlace position={position} setPosition={setPosition} />
        </MapContainer>
      </div>
      {position ? (
        <p className="text-xs text-emerald-400 mt-3 flex flex-wrap items-center gap-x-3 gap-y-1">
          <CheckCircle size={15} /> {position.latitude}, {position.longitude}
          <button type="button" onClick={() => setPosition(null)} className="text-red-400 underline">Remove</button>
        </p>
      ) : (
        <p className="text-xs text-amber-400 mt-3">No location chosen yet.</p>
      )}
    </div>
  );
}

function SiteForm({ editing, onDone, onCancel }) {
  const [form, setForm] = useState(editing ? {
    site_code: editing.site_code,
    site_name: editing.site_name,
    location: editing.location || "",
    description: editing.description || "",
  } : EMPTY);
  const [position, setPosition] = useState(
    editing?.latitude != null && editing?.longitude != null
      ? { latitude: Number(editing.latitude), longitude: Number(editing.longitude) }
      : null
  );
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const set = key => e => setForm({ ...form, [key]: e.target.value });

  const submit = async e => {
    e.preventDefault();
    if (!position) {
      setError("Choose the site's location on the map.");
      return;
    }
    setSaving(true);
    setError("");
    const { site_code, ...rest } = form;
    try {
      await request(editing ? `/sites/${editing.id}` : "/sites", {
        method: editing ? "PUT" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...(editing ? {} : { site_code }), ...rest, ...position }),
      });
      await onDone();
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  };

  return (
    <Card className="p-5 sm:p-6 mb-7">
      <div className="flex justify-between items-center mb-6">
        <h2 className="font-semibold text-lg">{editing ? `Edit ${editing.site_name}` : "Register a mining site"}</h2>
        <button type="button" onClick={onCancel} aria-label="Close" className="p-2 text-slate-400 hover:text-white">
          <X />
        </button>
      </div>
      <form onSubmit={submit} className="space-y-5">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <Field label="Site code" htmlFor="site_code" hint={editing ? "The code cannot be changed." : null}>
            <input id="site_code" required disabled={!!editing} value={form.site_code} onChange={set("site_code")}
              placeholder="For example JHARIA_01" className={`${inputClass} disabled:opacity-60`} />
          </Field>
          <Field label="Site name" htmlFor="site_name">
            <input id="site_name" required value={form.site_name} onChange={set("site_name")}
              placeholder="For example Jharia Coalfield" className={inputClass} />
          </Field>
          <Field label="Location" htmlFor="location">
            <input id="location" required value={form.location} onChange={set("location")}
              placeholder="For example Jharkhand, India" className={inputClass} />
          </Field>
          <Field label="Description (optional)" htmlFor="description">
            <input id="description" value={form.description} onChange={set("description")} className={inputClass} />
          </Field>
        </div>
        <LocationPicker position={position} setPosition={setPosition} />
        <ErrorNote>{error}</ErrorNote>
        <Button type="submit" disabled={saving} className="w-full sm:w-auto">
          {saving ? <Loader2 size={18} className="animate-spin" /> : <Save size={18} />}
          {saving ? "Saving..." : "Save site"}
        </Button>
      </form>
    </Card>
  );
}

export default function MiningSites({ data, refresh, canEdit }) {
  const { sites } = data;
  // null: no form. "new": a new site. Otherwise the site being edited.
  const [form, setForm] = useState(null);
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");

  const remove = async site => {
    if (!window.confirm(`Delete ${site.site_name}? This cannot be undone.`)) return;
    setError("");
    try {
      await request(`/sites/${site.id}`, { method: "DELETE" });
      await refresh();
    } catch (err) {
      setError(err.message);
    }
  };

  const shown = sites.filter(site =>
    `${site.site_name} ${site.site_code} ${site.location}`.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <>
      <PageHeader
        title="Mining sites"
        description="The places MineWatch monitors, with their map locations."
        action={canEdit && !form && (
          <Button onClick={() => setForm("new")} className="w-full sm:w-auto"><Plus size={18} /> Add site</Button>
        )}
      />

      {form && (
        <SiteForm
          key={form === "new" ? "new" : form.id}
          editing={form === "new" ? null : form}
          onCancel={() => setForm(null)}
          onDone={async () => { setForm(null); await refresh(); }}
        />
      )}

      <div className="mb-5"><ErrorNote>{error}</ErrorNote></div>

      <Card className="px-4 py-1 mb-6 flex items-center gap-3">
        <Search size={18} className="text-slate-400 shrink-0" />
        <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search sites"
          aria-label="Search sites" className="bg-transparent w-full outline-none py-3 text-sm" />
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
        {shown.map(site => (
          <Card key={site.id} className="p-5 sm:p-6 flex flex-col">
            <div className="flex items-start gap-4">
              <div className="p-3 bg-emerald-500/10 rounded-xl shrink-0"><Mountain className="text-emerald-400" /></div>
              <div className="min-w-0">
                <h2 className="text-lg font-semibold break-words">{site.site_name}</h2>
                <p className="text-emerald-400 text-xs mt-1 break-all">{site.site_code}</p>
              </div>
            </div>
            <p className="text-sm text-slate-300 mt-4 flex gap-2"><MapPin size={16} className="shrink-0 mt-0.5" /> {site.location || "No location name"}</p>
            {site.description && <p className="text-sm text-slate-400 mt-2">{site.description}</p>}
            <p className={`text-xs mt-3 ${site.latitude != null ? "text-slate-500" : "text-amber-400"}`}>
              {site.latitude != null && site.longitude != null
                ? `${site.latitude}, ${site.longitude}`
                : "Not on the map yet. Edit the site to place it."}
            </p>
            {canEdit && (
              <div className="flex gap-3 mt-auto pt-5">
                <SecondaryButton onClick={() => { setForm(site); window.scrollTo({ top: 0, behavior: "smooth" }); }} className="flex-1">
                  <Pencil size={15} /> Edit
                </SecondaryButton>
                <SecondaryButton tone="red" onClick={() => remove(site)} className="flex-1">
                  <Trash2 size={15} /> Delete
                </SecondaryButton>
              </div>
            )}
          </Card>
        ))}
      </div>
      {!shown.length && <Empty>{sites.length ? "No sites match your search." : "No mining sites yet."}</Empty>}
    </>
  );
}
