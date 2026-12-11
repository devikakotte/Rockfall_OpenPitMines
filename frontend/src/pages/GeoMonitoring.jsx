import { useState } from "react";
import { CloudSun, Layers, MapPin, Mountain, RefreshCw } from "lucide-react";
import ZoneMap from "../components/ZoneMap";
import { getWeather, getZones, terrainMapUrl } from "../services/api";
import { useAction, useApi } from "../hooks/useApi";
import { Card, EmptyState, ErrorBox, Loading, Notice, OpenMeteoAttribution, RiskBadge } from "../components/ui";
import { RISK_COLORS, RISK_ORDER, fmtNum, fmtTime } from "../utils/format";

export default function GeoMonitoring() {
  const { data, error, loading, reload } = useApi(getZones, []);
  const [sel, setSel] = useState(null); const [tab, setTab] = useState("map");
  const wx = useAction((id) => getWeather("current", { zone_id: id }));
  const zones = data?.items || []; const z = zones.find((x) => x.zone_id === sel);

  async function fetchWx() { const r = await wx.run(sel); if (r) reload(); }

  return (
    <>
      <div className="page-head"><div><h1>Geospatial Monitoring</h1><p>Ramagundam study area with the ten monitoring zones, coloured by their latest risk class. Click a zone for details.</p></div><span className="spacer" /><button className="btn" onClick={reload}><RefreshCw size={15} />Refresh</button></div>
      <Notice kind="warn" title="Illustrative zones">The zone locations are demonstration windows selected from DEM depression candidates. They are <strong>not</strong> surveyed mine boundaries. They can be replaced with real GeoJSON polygons later.</Notice>
      <div className="tabs" style={{ marginTop: 14 }} role="tablist">
        {[["map", "Zone map"], ["terrain", "Terrain maps (elevation & slope)"]].map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={`tab ${tab === k ? "active" : ""}`} onClick={() => setTab(k)}>{l}</button>)}
      </div>
      {loading && !data ? <Loading label="Loading zones…" /> : error ? <ErrorBox error={error} onRetry={reload} /> : tab === "terrain" ? (
        <div className="grid g2">
          {[["elevation", "Elevation (Copernicus GLO-30 DSM)"], ["slope", "Slope (Horn, 30 m pixels)"]].map(([k, t]) => <Card key={k} title={t} icon={<Mountain size={17} />}><img src={terrainMapUrl(k)} alt={`${t} map`} style={{ width: "100%", borderRadius: 8 }} /><p className="small muted">Red outlines are the illustrative zones. 30 m pixels do not resolve mine benches; slopes are smoothed. Surface model: includes canopy and spoil heaps.</p></Card>)}
        </div>
      ) : (
        <div className="grid g-main">
          <div className="stack">
            <ZoneMap zones={zones} selectedId={sel} onSelect={setSel} />
            <div className="legend" aria-label="map legend">{RISK_ORDER.map((k) => <span key={k}><i style={{ background: RISK_COLORS[k] }} />{k}</span>)}<span className="muted">· Polygons are illustrative zones</span></div>
          </div>
          <div className="stack">
            <Card title={z ? `${z.zone_id} – ${z.name}` : "Zone information"} icon={<MapPin size={17} />}>
              {!z ? <EmptyState title="Select a zone" icon={<Layers size={32} />}>Click a polygon on the map or choose from the list below.</EmptyState> : (
                <div className="stack">
                  <div className="row"><RiskBadge level={z.risk_class} /><span className="tag warn">illustrative location</span></div>
                  <dl className="kv"><dt>Centroid</dt><dd>{z.centroid_lat.toFixed(4)}, {z.centroid_lon.toFixed(4)}</dd><dt>Mean elevation</dt><dd>{fmtNum(z.elevation_mean_m)} m</dd><dt>Mean slope</dt><dd>{fmtNum(z.slope_mean_deg)}°</dd><dt>Last updated</dt><dd>{fmtTime(z.last_updated)}</dd></dl>
                  <div><h3>Latest detection</h3>{z.latest_detection ? <div className="small">#{z.latest_detection.detection_id} · {fmtTime(z.latest_detection.created_at)}<br />rockfall {z.latest_detection.rockfall} · loose rock {z.latest_detection.loose_rock} · crack {z.latest_detection.crack}</div> : <div className="small muted">No image analysed for this zone yet.</div>}</div>
                  <div><h3>Weather</h3>{z.latest_weather ? <div className="small"><span className={`tag ${z.latest_weather.data_type}`}>{z.latest_weather.data_type}</span> observed {fmtTime(z.latest_weather.observed_at)}<dl className="kv" style={{ marginTop: 6 }}><dt>Temperature</dt><dd>{fmtNum(z.latest_weather.temperature_c)} °C</dd><dt>Humidity</dt><dd>{fmtNum(z.latest_weather.relative_humidity_pct, 0)} %</dd><dt>Wind</dt><dd>{fmtNum(z.latest_weather.wind_speed_kmh)} km/h</dd><dt>Precipitation</dt><dd>{fmtNum(z.latest_weather.precipitation_mm)} mm</dd></dl></div> : <div className="small muted">No stored weather observation.</div>}
                    <div className="row" style={{ marginTop: 8 }}><button className="btn sm" onClick={fetchWx} disabled={wx.loading}><CloudSun size={14} />{wx.loading ? "Fetching…" : "Fetch current weather"}</button><OpenMeteoAttribution /></div>{wx.error && <div style={{ marginTop: 8 }}><ErrorBox error={wx.error} /></div>}</div>
                  <div className="small muted">{z.location_note}</div>
                </div>)}
            </Card>
            <Card title="Zones" icon={<Layers size={17} />} flush>
              <div className="zone-list scroll-y">{zones.map((x) => <button key={x.zone_id} className={sel === x.zone_id ? "sel" : ""} onClick={() => setSel(x.zone_id)}><span className="badge" style={{ background: RISK_COLORS[x.risk_class] || RISK_COLORS["Not assessed"], color: x.risk_class === "Moderate" ? "#3d2b00" : "#fff", minWidth: 40, justifyContent: "center" }}>{x.zone_id}</span><span>{x.name}</span><span className="spacer" /><span className="small muted">{fmtNum(x.slope_mean_deg)}° · {fmtNum(x.elevation_mean_m, 0)} m</span></button>)}</div>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}
