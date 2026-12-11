import { useEffect, useMemo, useState } from "react";
import { CloudRain, CloudSun, Droplets, Thermometer, Wind } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, Tooltip, XAxis, YAxis } from "recharts";
import { getWeather, getWeatherStatus, getZones } from "../services/api";
import { useAction, useApi } from "../hooks/useApi";
import { Card, Chart, EmptyState, ErrorBox, Field, Loading, Notice, OpenMeteoAttribution, Stat } from "../components/ui";
import { addDays, fmtNum, fmtTime, fmtUtc, validateWeatherRange, ymd } from "../utils/format";

const hh = (iso) => { const d = new Date(iso); return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")} ${String(d.getHours()).padStart(2, "0")}:00`; };

function WxView({ res }) {
  const rows = useMemo(() => res.observations.map((o) => ({ ...o, label: hh(o.observed_at) })), [res]);
  const total = rows.reduce((s, r) => s + (r.precipitation_mm || 0), 0);
  return (
    <div className="stack">
      <div className="row"><span className={`tag ${res.data_type}`}>{res.data_type}</span><span className="small muted">Zone {res.location.zone_id || "(coordinates)"} · {res.location.latitude.toFixed(3)}, {res.location.longitude.toFixed(3)} · retrieved {fmtTime(res.retrieved_at_utc)}{res.cached ? " (cached)" : ""}</span><span className="spacer" /><OpenMeteoAttribution /></div>
      {res.quality.n_missing_values > 0 && <Notice kind="warn">{res.quality.n_missing_values} value(s) were missing from the source and are left empty (nothing is estimated).</Notice>}
      {res.storage_note && <div className="small muted">Storage: {res.stored ? "saved" : "not saved"} – {res.storage_note}</div>}
      {rows.length > 1 && (
        <div className="grid g2">
          <Card title="Temperature & humidity" icon={<Thermometer size={16} />}><Chart height={230}><LineChart data={rows}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="label" fontSize={10} minTickGap={40} /><YAxis yAxisId="t" fontSize={11} unit="°" /><YAxis yAxisId="h" orientation="right" fontSize={11} unit="%" /><Tooltip /><Legend />
            <Line yAxisId="t" type="monotone" dataKey="temperature_c" name="Temperature °C" stroke="#d64545" dot={false} /><Line yAxisId="h" type="monotone" dataKey="relative_humidity_pct" name="Humidity %" stroke="#2d6cdf" dot={false} /></LineChart></Chart></Card>
          <Card title={`Precipitation (total ${total.toFixed(1)} mm) & wind`} icon={<CloudRain size={16} />}><Chart height={230}><BarChart data={rows}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="label" fontSize={10} minTickGap={40} /><YAxis fontSize={11} /><Tooltip /><Legend />
            <Bar dataKey="precipitation_mm" name="Precipitation mm" fill="#2d6cdf" /><Bar dataKey="wind_speed_kmh" name="Wind km/h" fill="#8b949e" /></BarChart></Chart></Card>
        </div>)}
      <Card title={`Observations (${rows.length})`} flush><div className="scroll-y"><table><thead><tr><th>Time (UTC)</th><th>Local time</th><th>Type</th><th>Temp °C</th><th>Humidity %</th><th>Wind km/h</th><th>Precip. mm</th></tr></thead><tbody>
        {rows.slice(0, 500).map((o) => <tr key={o.observed_at}><td className="mono">{fmtUtc(o.observed_at)}</td><td className="small">{fmtTime(o.observed_at)}</td><td><span className={`tag ${o.data_type}`}>{o.data_type}</span></td><td>{fmtNum(o.temperature_c)}</td><td>{fmtNum(o.relative_humidity_pct, 0)}</td><td>{fmtNum(o.wind_speed_kmh)}</td><td>{fmtNum(o.precipitation_mm)}</td></tr>)}</tbody></table></div></Card>
    </div>
  );
}

export default function WeatherMonitoring() {
  const zones = useApi(getZones, []); const [zone, setZone] = useState(""); const [tab, setTab] = useState("current"); const [days, setDays] = useState(3);
  const today = new Date(); const [start, setStart] = useState(ymd(addDays(today, -14))); const [end, setEnd] = useState(ymd(addDays(today, -1))); const [applied, setApplied] = useState({ start, end }); const [rangeError, setRangeError] = useState(null);
  useEffect(() => { if (!zone && zones.data?.items?.length) setZone(zones.data.items[0].zone_id); }, [zones.data, zone]);

  const weather = useApi(async () => {
    if (!zone || tab === "status") return null;
    if (tab === "current") return getWeather("current", { zone_id: zone });
    if (tab === "forecast") return getWeather("forecast", { zone_id: zone, days });
    return getWeather("historical", { zone_id: zone, start_date: applied.start, end_date: applied.end });
  }, [zone, tab, days, applied]);
  const status = useApi(() => getWeatherStatus(false), []); const probe = useAction(() => getWeatherStatus(true));
  const cur = tab === "current" && weather.data?.observations?.[0];

  function applyRange(e) { e.preventDefault(); const err = validateWeatherRange(start, end); setRangeError(err); if (!err) setApplied({ start, end }); }
  const st = probe.data || status.data;
  return (
    <>
      <div className="page-head"><div><h1>Weather Monitoring</h1><p>Rainfall, temperature, humidity and wind from Open-Meteo for the selected zone’s coordinates. All requests go through the backend.</p></div></div>
      <div className="row" style={{ marginBottom: 12 }}>
        <Field label="Zone"><select value={zone} onChange={(e) => setZone(e.target.value)} aria-label="Weather zone" style={{ minWidth: 220 }}>{(zones.data?.items || []).map((z) => <option key={z.zone_id} value={z.zone_id}>{z.zone_id} – {z.name}</option>)}</select></Field>
        <span className="small muted" style={{ alignSelf: "flex-end", paddingBottom: 9 }}>Zone coordinates are illustrative; values are gridded model data, not on-site gauges.</span>
      </div>
      <div className="tabs" role="tablist">{[["current", "Current"], ["forecast", "Forecast"], ["historical", "Historical"], ["status", "API status"]].map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={`tab ${tab === k ? "active" : ""}`} onClick={() => setTab(k)}>{l}</button>)}</div>
      {tab === "forecast" && <div className="row" style={{ marginBottom: 12 }}><Field label="Forecast days"><select value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Forecast days">{[1, 2, 3, 5, 7, 10, 16].map((d) => <option key={d} value={d}>{d}</option>)}</select></Field></div>}
      {tab === "historical" && (
        <form className="row" onSubmit={applyRange} style={{ marginBottom: 12, alignItems: "flex-end" }} aria-label="historical range form">
          <Field label="Start date"><input type="date" value={start} onChange={(e) => setStart(e.target.value)} aria-label="Start date" /></Field>
          <Field label="End date"><input type="date" value={end} onChange={(e) => setEnd(e.target.value)} aria-label="End date" /></Field>
          <button className="btn primary" type="submit">Load history</button>{rangeError && <span className="alert-box error" role="alert">{rangeError}</span>}
        </form>)}
      {tab === "status" ? (
        <Card title="Open-Meteo API availability" icon={<CloudSun size={17} />} actions={<button className="btn sm" onClick={() => probe.run()} disabled={probe.loading}>{probe.loading ? "Checking…" : "Check Open-Meteo now"}</button>}>
          {status.loading && !st ? <Loading /> : status.error ? <ErrorBox error={status.error} /> : (
            <div className="stack"><div className="row"><span className={`tag ${st.service_status === "ok" ? "resolved" : st.service_status === "unavailable" ? "open" : "acknowledged"}`}>{st.service_status}</span>{st.probe_performed && <span className="small muted">live probe performed</span>}</div>
              <dl className="kv"><dt>Last success</dt><dd>{fmtTime(st.last_success_utc)}</dd><dt>Last error</dt><dd>{st.last_error ? `${st.last_error} (${fmtTime(st.last_error_utc)})` : "none"}</dd><dt>Calls today (UTC)</dt><dd>{st.calls_today_utc} / {st.daily_budget}</dd><dt>Cached responses</dt><dd>{st.cache_entries}</dd><dt>Database</dt><dd>{st.database_configured ? "configured" : "not configured"}</dd></dl>
              <div className="small muted">{st.free_tier_limits}</div><OpenMeteoAttribution />{probe.error && <ErrorBox error={probe.error} />}</div>)}
        </Card>
      ) : weather.loading && !weather.data ? <Loading label="Retrieving weather from Open-Meteo…" /> : weather.error ? (
        <div className="stack"><Notice kind="error" title="Weather unavailable">{weather.error.message} <span className="small">No weather values are shown or stored while the service is unavailable.</span></Notice><div><button className="btn sm" onClick={weather.reload}>Try again</button></div></div>
      ) : !weather.data ? <EmptyState title="Select a zone" /> : (
        <div className="stack">
          {cur && <div className="grid g4"><Stat icon={<Thermometer size={20} />} value={`${fmtNum(cur.temperature_c)} °C`} label="Temperature (2 m)" /><Stat icon={<Droplets size={20} />} value={`${fmtNum(cur.relative_humidity_pct, 0)} %`} label="Relative humidity (2 m)" /><Stat icon={<Wind size={20} />} value={`${fmtNum(cur.wind_speed_kmh)} km/h`} label="Wind speed (10 m)" /><Stat icon={<CloudRain size={20} />} value={`${fmtNum(cur.precipitation_mm)} mm`} label={`Precipitation · ${fmtTime(cur.observed_at)}`} /></div>}
          <WxView res={weather.data} />
        </div>)}
    </>
  );
}
