import { groupSites } from "./helpers";

export default function SiteOptions({ sites }) {
  return groupSites(sites).map(([country, list]) => (
    <optgroup key={country} label={country}>
      {list.map(site => {
        const region = site.location?.includes(",") ? site.location.split(",")[0].trim() : "";
        return (
          <option key={site.id} value={site.id}>
            {site.site_name}{region ? ` · ${region}` : ""}
          </option>
        );
      })}
    </optgroup>
  ));
}

// What the chosen site is, shown under the dropdown.
export function SiteSummary({ site }) {
  if (!site) return null;
  return (
    <p className="text-sm text-slate-400 mt-3 md:max-w-2xl">
      <span className="text-slate-200">{site.location || "Location not set"}</span>
      {site.description && <> · {site.description}</>}
    </p>
  );
}
