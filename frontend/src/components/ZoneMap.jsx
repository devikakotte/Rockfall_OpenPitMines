import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { RISK_COLORS } from "../utils/format";

/** Leaflet map of the monitoring zones, coloured by risk class. Zones are ILLUSTRATIVE unless real boundaries are loaded. */
export default function ZoneMap({ zones, selectedId, onSelect, height = 560 }) {
  const el = useRef(null); const map = useRef(null); const layer = useRef(null); const cb = useRef(onSelect);
  useEffect(() => { cb.current = onSelect; }, [onSelect]);

  useEffect(() => {
    map.current = L.map(el.current, { zoomControl: true, scrollWheelZoom: true }).setView([18.75, 79.47], 11);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' }).addTo(map.current);
    layer.current = L.layerGroup().addTo(map.current);
    return () => { map.current.remove(); map.current = null; };
  }, []);

  useEffect(() => {
    if (!map.current || !layer.current) return;
    layer.current.clearLayers(); const bounds = [];
    (zones || []).forEach((z) => {
      const color = RISK_COLORS[z.risk_class] || RISK_COLORS["Not assessed"]; const sel = z.zone_id === selectedId;
      const poly = L.geoJSON(z.geometry, { style: { color: sel ? "#111" : color, weight: sel ? 3 : 2, fillColor: color, fillOpacity: sel ? 0.55 : 0.4 } });
      poly.bindTooltip(`${z.zone_id} · ${z.risk_class} (illustrative)`, { sticky: true });
      poly.on("click", () => cb.current && cb.current(z.zone_id)); poly.addTo(layer.current);
      const dot = L.circleMarker([z.centroid_lat, z.centroid_lon], { radius: 6, color: "#fff", weight: 2, fillColor: color, fillOpacity: 1 });
      dot.bindTooltip(`${z.zone_id}`, { permanent: true, direction: "top", offset: [0, -6], className: "tooltip-zone" });
      dot.on("click", () => cb.current && cb.current(z.zone_id)); dot.addTo(layer.current);
      bounds.push([z.centroid_lat, z.centroid_lon]);
    });
    if (bounds.length) { try { map.current.fitBounds(bounds, { padding: [40, 40], maxZoom: 12 }); } catch { /* jsdom has no layout */ } }
  }, [zones, selectedId]);

  return <div ref={el} className="map-box" style={{ height }} data-testid="zone-map" role="application" aria-label="Map of monitoring zones" />;
}
