import L from "leaflet";

// Leaflet's default marker images do not survive bundling, so draw a dot.
export function dotIcon(color) {
  return L.divIcon({
    className: "",
    html: `<div style="width:17px;height:17px;background:${color};border:3px solid white;border-radius:50%;box-shadow:0 0 14px ${color}"></div>`,
    iconSize: [17, 17],
    iconAnchor: [8, 8],
  });
}
