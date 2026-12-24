// Shared values and functions. Components live in the .jsx files.
export const inputClass =
  "w-full bg-[#0b1720] border border-slate-700 rounded-xl px-4 py-3 text-sm";

export const tooltipStyle = {
  background: "#10232b", border: "1px solid #28534e", borderRadius: 12, color: "#fff",
};

export const formatDate = date =>
  date ? new Date(date.replace(" ", "T") + "Z").toLocaleString() : "N/A";

export const isOpen = alert => String(alert.status).toLowerCase() === "open";
