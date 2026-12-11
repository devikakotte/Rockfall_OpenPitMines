import { useState } from "react";
import { Link } from "react-router-dom";
import { Activity, AlertTriangle, Bell, CloudSun, DatabaseZap, Layers, MapPin, RefreshCw, ShieldAlert } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, Tooltip, XAxis, YAxis } from "recharts";
import { getConsistency, getDashboard, getWeather, getZones } from "../services/api";
import { useAction, useApi } from "../hooks/useApi";
import { Card, Chart, EmptyState, ErrorBox, ExperimentalBanner, Loading, Notice, OpenMeteoAttribution, RiskBadge, Stat } from "../components/ui";
import { RISK_COLORS, RISK_ORDER, fmtNum, fmtTime } from "../utils/format";

export default function Dashboard() {
  const { data, error, loading, reload } = useApi(getDashboard, []);
  const cons = useAction(getConsistency);
  const [wx, setWx] = useState({ running: false, done: 0, total: 0, failed: 0, lastError: null });

  async function fetchAllWeather() {
    setWx({ running: true, done: 0, total: 0, failed: 0, lastError: null });
    try {
      const zs = (await getZones()).items; let failed = 0, lastError = null;
      setWx((s) => ({ ...s, total: zs.length }));
      for (const z of zs) {
        try { await getWeather("current", { zone_id: z.zone_id }); } catch (e) { failed += 1; lastError = e.normalized?.message || e.message; }
        setWx((s) => ({ ...s, done: s.done + 1, failed, lastError }));
      }
    } catch (e) { setWx((s) => ({ ...s, lastError: e.normalized?.message || e.message, failed: 1 })); }
    setWx((s) => ({ ...s, running: false })); reload();
  }

  if (loading && !data) return <Loading label="Loading dashboard…" />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const d = data; const dist = d.risk_distribution || {};
  const pie = RISK_ORDER.map((k) => ({ name: k, value: dist[k] ?? dist[k === "Not assessed" ? "Not assessed" : k] ?? 0 })).filter((x) => x.value > 0);
  const trend = d.risk_trend || [];

  return (
    <>
      <div className="page-head"><div><h1>Mine Monitoring Dashboard</h1><p>Overview of the {d.total_zones} monitoring zones for the Ramagundam study area. {d.zones_are_illustrative && <span className="tag warn">Illustrative zones – not surveyed boundaries</span>}</p></div><span className="spacer" /><button className="btn" onClick={reload}><RefreshCw size={15} />Refresh</button></div>
      <ExperimentalBanner />
      <div className="grid g4" style={{ marginBottom: 16 }}>
        <Stat icon={<Layers size={20} />} value={d.total_zones} label="Monitoring zones" accent="info" />
        <Stat icon={<ShieldAlert size={20} />} value={dist.High ?? 0} label="High-risk zones" accent="high" />
        <Stat icon={<Activity size={20} />} value={(dist.Low ?? 0) + (dist.Moderate ?? 0) + (dist.High ?? 0)} label="Zones assessed" accent="mod" />
        <Stat icon={<Bell size={20} />} value={d.n_open_alerts} label="Open alerts" accent={d.n_open_alerts ? "high" : "low"} />
      </div>
      <div className="grid g-main">
        <div className="stack">
          <Card title="Risk category distribution" icon={<Activity size={17} />}>
            {d.empty?.no_assessments && <Notice kind="info">No risk assessment has been run yet. Open <Link to="/monitoring">Image Monitoring</Link>, analyse an image for a zone, then run a risk assessment.</Notice>}
            <div className="grid g2" style={{ alignItems: "center" }}>
              <Chart height={230}>
                <PieChart><Pie data={pie} dataKey="value" nameKey="name" innerRadius={50} outerRadius={85} paddingAngle={2}>{pie.map((p) => <Cell key={p.name} fill={RISK_COLORS[p.name]} />)}</Pie><Tooltip /></PieChart>
              </Chart>
              <div className="stack" style={{ gap: 8 }}>{RISK_ORDER.map((k) => <div key={k} className="row"><span className="badge" style={{ background: RISK_COLORS[k], color: k === "Moderate" ? "#3d2b00" : "#fff", minWidth: 100, justifyContent: "center" }}>{k}</span><strong>{dist[k] ?? 0}</strong><span className="muted small">zones</span></div>)}</div>
            </div>
          </Card>
          <Card title="Risk trend (last 14 days)" icon={<Activity size={17} />}>
            {trend.length === 0 ? <EmptyState title="No risk predictions in the last 14 days" /> : (
              <Chart height={230}><BarChart data={trend}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="date" fontSize={11} /><YAxis allowDecimals={false} fontSize={11} /><Tooltip /><Legend />
                {["Low", "Moderate", "High"].map((k) => <Bar key={k} dataKey={k} stackId="a" fill={RISK_COLORS[k]} />)}</BarChart></Chart>
            )}
          </Card>
          <Card title="Latest detection results" icon={<Layers size={17} />} flush actions={<Link to="/monitoring" className="small">Analyse an image →</Link>}>
            {d.latest_detections.length === 0 ? <EmptyState title="No detections yet">Upload an image under Image Monitoring.</EmptyState> : (
              <div className="scroll-x"><table><thead><tr><th>ID</th><th>Zone</th><th>Time</th><th>Rockfall</th><th>Loose rock</th><th>Crack</th><th>Avg conf.</th></tr></thead>
                <tbody>{d.latest_detections.map((x) => <tr key={x.id}><td>#{x.id}</td><td>{x.zone_id || "—"}</td><td>{fmtTime(x.created_at)}</td><td>{x.rockfall}</td><td>{x.loose_rock}</td><td>{x.crack}</td><td>{fmtNum(x.avg_confidence, 2)}</td></tr>)}</tbody></table></div>
            )}
          </Card>
        </div>
        <div className="stack">
          <Card title="Recent alerts" icon={<Bell size={17} />} flush actions={<Link to="/alerts" className="small">All alerts →</Link>}>
            {d.recent_alerts.length === 0 ? <EmptyState title="No alerts">Alerts are raised when a zone is assessed as Moderate or High.</EmptyState> : (
              <div className="stack" style={{ gap: 0 }}>{d.recent_alerts.map((a) => <div key={a.alert_code} className="row" style={{ padding: "10px 16px", borderBottom: "1px solid #eef0f2" }}><RiskBadge level={a.risk_level} /><div><strong>{a.zone_id}</strong> <span className="mono muted">{a.alert_code}</span><div className="small muted">{fmtTime(a.created_at)}</div></div><span className="spacer" /><span className={`tag ${a.status}`}>{a.status}</span></div>)}</div>
            )}
          </Card>
          <Card title="Weather summary" icon={<CloudSun size={17} />} actions={<button className="btn sm" onClick={fetchAllWeather} disabled={wx.running}>{wx.running ? `Fetching ${wx.done}/${wx.total || "…"}` : "Fetch current weather"}</button>}>
            {wx.lastError && <Notice kind="warn" title={`${wx.failed} zone(s) failed`}>{wx.lastError}</Notice>}
            {d.weather_summary ? (
              <dl className="kv"><dt>Zones with data</dt><dd>{d.weather_summary.zones_with_data}</dd><dt>Mean temperature</dt><dd>{fmtNum(d.weather_summary.mean_temperature_c)} °C</dd><dt>Mean humidity</dt><dd>{fmtNum(d.weather_summary.mean_humidity_pct, 0)} %</dd><dt>Mean wind</dt><dd>{fmtNum(d.weather_summary.mean_wind_kmh)} km/h</dd><dt>Max precipitation</dt><dd>{fmtNum(d.weather_summary.max_precipitation_mm)} mm</dd><dt>Latest observation</dt><dd>{fmtTime(d.weather_summary.latest_observation)}</dd></dl>
            ) : <EmptyState title="No stored weather yet" icon={<CloudSun size={32} />}>Press “Fetch current weather” to retrieve and store current conditions for every zone.</EmptyState>}
            <div style={{ marginTop: 8 }}><OpenMeteoAttribution /></div>
          </Card>
          <Card title="Data consistency check" icon={<DatabaseZap size={17} />} actions={<button className="btn sm" onClick={() => cons.run()} disabled={cons.loading}>{cons.loading ? "Checking…" : "Run check"}</button>}>
            {cons.error && <ErrorBox error={cons.error} />}
            {!cons.data && !cons.error && <div className="small muted">Validates the database: relationships, stored detections, risk features re-derived from their sources, alerts, reports.</div>}
            {cons.data && (
              <div className="stack" style={{ gap: 8 }}>
                <Notice kind={cons.data.failed ? "error" : cons.data.warnings ? "warn" : "ok"} title={`${cons.data.passed} passed · ${cons.data.warnings} warnings · ${cons.data.failed} failed`} />
                {cons.data.checks.filter((c) => c.status !== "pass").map((c) => <div key={c.name} className="small"><span className={`tag ${c.status === "fail" ? "open" : "acknowledged"}`}>{c.status}</span> <strong>{c.name}</strong>: {c.detail}</div>)}
              </div>)}
          </Card>
          <Card title="Recent monitoring activity" icon={<MapPin size={17} />} flush>
            {d.recent_activity.length === 0 ? <EmptyState title="No activity yet" /> : <div className="scroll-y">{d.recent_activity.map((a, i) => <div key={i} style={{ padding: "8px 16px", borderBottom: "1px solid #eef0f2" }}><span className="tag">{a.type.replace("_", " ")}</span> <span className="small">{a.detail}</span><div className="small muted">{fmtTime(a.time)}</div></div>)}</div>}
          </Card>
        </div>
      </div>
      <p className="small muted" style={{ marginTop: 14 }}><AlertTriangle size={12} style={{ verticalAlign: -1 }} /> {d.model_notice}</p>
    </>
  );
}
