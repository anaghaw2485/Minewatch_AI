// Shared values and functions. Components live in the .jsx files.
export const inputClass =
  "w-full bg-[#0b1720] border border-slate-700 rounded-xl px-4 py-3 text-sm";

export const tooltipStyle = {
  background: "#10232b", border: "1px solid #28534e", borderRadius: 12, color: "#fff",
};

export const formatDate = date =>
  date ? new Date(date.replace(" ", "T") + "Z").toLocaleString() : "N/A";

export const isOpen = alert => String(alert.status).toLowerCase() === "open";

// Site choices grouped by country, A to Z, for every site dropdown.
// The country is the last part of the location: "Jharkhand, India" -> "India".
const countryOf = site => site.location?.split(",").pop().trim() || "Other";

export function groupSites(sites) {
  const groups = new Map();
  for (const site of [...sites].sort((a, b) => a.site_name.localeCompare(b.site_name))) {
    const country = countryOf(site);
    if (!groups.has(country)) groups.set(country, []);
    groups.get(country).push(site);
  }
  return [...groups].sort(([a], [b]) => (a === "Other") - (b === "Other") || a.localeCompare(b));
}
