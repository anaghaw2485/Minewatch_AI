import { useEffect, useState } from "react";
import { MapContainer, Marker, Popup, useMap } from "react-leaflet";
import { BaseTiles } from "../components/mapParts";
import { Card, PageHeader } from "../components/ui";
import { inputClass, isOpen } from "../components/helpers";
import { dotIcon } from "../components/mapIcon";
import SiteOptions from "../components/SiteOptions";

const STATUSES = [
  ["Not analysed", "#06b6d4"],
  ["Analysed", "#22c55e"],
  ["Needs review", "#f97316"],
  ["High risk", "#ef4444"],
];
const ICONS = Object.fromEntries(STATUSES.map(([label, color]) => [label, dotIcon(color)]));

// Re-centres only when the sites shown change, not on every data refresh.
function FitToSites({ pointsKey }) {
  const map = useMap();
  useEffect(() => {
    const points = JSON.parse(pointsKey);
    if (points.length) map.fitBounds(points, { padding: [40, 40], maxZoom: 10 });
  }, [pointsKey, map]);
  return null;
}

export default function MiningMap({ data }) {
  const { sites, analyses, alerts } = data;
  const [selected, setSelected] = useState("all");

  const mapped = sites.filter(s =>
    s.latitude != null && s.longitude != null && Math.abs(s.latitude) <= 90 && Math.abs(s.longitude) <= 180
  );
  const visible = selected === "all" ? mapped : mapped.filter(s => String(s.id) === selected);
  const pointsKey = JSON.stringify(visible.map(s => [Number(s.latitude), Number(s.longitude)]));

  const status = site => {
    const open = alerts.filter(a => Number(a.site_id) === Number(site.id) && isOpen(a));
    if (open.some(a => String(a.severity).toLowerCase() === "high")) return "High risk";
    if (open.length) return "Needs review";
    return analyses.some(a => Number(a.site_id) === Number(site.id)) ? "Analysed" : "Not analysed";
  };

  return (
    <>
      <PageHeader
        title="Map"
        description={`${mapped.length} of ${sites.length} sites are on the map.`}
        action={
          <select value={selected} onChange={e => setSelected(e.target.value)} aria-label="Show"
            className={`${inputClass} sm:w-64`}>
            <option value="all">All sites</option>
            <SiteOptions sites={mapped} />
          </select>
        }
      />
      <Card className="p-2 sm:p-3">
        <div className="h-[60vh] min-h-80 rounded-xl overflow-hidden">
          <MapContainer center={[20.5937, 78.9629]} zoom={4} scrollWheelZoom className="h-full w-full">
            <BaseTiles />
            <FitToSites pointsKey={pointsKey} />
            {visible.map(site => {
              const label = status(site);
              return (
                <Marker key={site.id} position={[Number(site.latitude), Number(site.longitude)]} icon={ICONS[label]}>
                  <Popup>
                    <strong>{site.site_name}</strong><br />
                    {site.location}<br />
                    Analyses: {analyses.filter(a => Number(a.site_id) === Number(site.id)).length}<br />
                    Status: {label}
                  </Popup>
                </Marker>
              );
            })}
          </MapContainer>
        </div>
      </Card>
      <ul className="flex flex-wrap gap-x-6 gap-y-3 mt-5 text-sm text-slate-300">
        {STATUSES.map(([label, color]) => (
          <li key={label} className="flex items-center gap-2">
            <span className="w-3 h-3 rounded-full" style={{ background: color }} /> {label}
          </li>
        ))}
      </ul>
      {!mapped.length && <p className="text-amber-400 mt-5 text-sm">No site is on the map yet. Edit a site to place it.</p>}
    </>
  );
}
