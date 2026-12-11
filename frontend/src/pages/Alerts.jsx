import { useState } from "react";
import { Bell, CheckCircle2, Eye, ShieldAlert } from "lucide-react";
import { getAlerts, getZones, updateAlert } from "../services/api";
import { useAction, useApi } from "../hooks/useApi";
import { Card, EmptyState, ErrorBox, ExperimentalBanner, Field, Loading, Modal, Notice, ProbBar, RiskBadge } from "../components/ui";
import { fmtTime } from "../utils/format";

const PAGE = 15;
function Detail({ a, onClose, onChanged }) {
  const [note, setNote] = useState(a.note || ""); const act = useAction((status) => updateAlert(a.alert_id, status, note));
  async function go(status) { const r = await act.run(status); if (r) onChanged(r); }
  const ev = a.evidence || {};
  return (
    <Modal title={`Alert ${a.alert_code}`} onClose={onClose}>
      <div className="stack">
        <div className="row"><RiskBadge level={a.risk_level} /><span className={`tag ${a.status}`}>{a.status}</span><span>Zone <strong>{a.zone_id}</strong></span><span className="small muted">raised {fmtTime(a.created_at)} · last seen {fmtTime(a.last_seen_at)} · {a.occurrences}× </span></div>
        <Notice kind="warn">{a.disclaimer}</Notice>
        <div className="grid g2">
          <div><h3>Supporting model output</h3><div style={{ margin: "8px 0" }}><ProbBar probabilities={ev.probabilities} /></div><div className="small muted">Input: {ev.input_source === "manual" ? "manual what-if values (not measured)" : "pipeline (detection + DEM + Open-Meteo)"} · weather hour: {fmtTime(ev.weather_feature_time)}</div>
            {ev.out_of_training_range?.length > 0 && <Notice kind="warn" title="Outside training range">{ev.out_of_training_range.map((o) => `${o.feature}=${o.value}`).join(", ")}</Notice>}
            {ev.low_confidence_detections_ignored > 0 && <div className="small muted">{ev.low_confidence_detections_ignored} detection(s) below confidence {ev.feature_confidence_threshold} were ignored.</div>}</div>
          <div><h3>Feature values</h3><dl className="kv">{Object.entries(ev.features || {}).map(([k, v]) => [<dt key={k + "k"}>{k}</dt>, <dd key={k + "v"}>{v}</dd>])}</dl></div>
        </div>
        {ev.top_contributing_factors?.length > 0 && <div><h3>Main contributing factors</h3><ul style={{ margin: "4px 0 0 16px" }}>{ev.top_contributing_factors.map((t) => <li key={t.feature}><code>{t.feature}</code> = {t.value}</li>)}</ul></div>}
        <div className="small muted">{ev.model_status}</div>
        {a.status !== "resolved" ? (
          <div className="stack"><Field label="Note (optional)"><textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} aria-label="Alert note" maxLength={2000} /></Field>
            <div className="row">{a.status === "open" && <button className="btn" onClick={() => go("acknowledged")} disabled={act.loading}><Eye size={15} />Acknowledge</button>}<button className="btn primary" onClick={() => go("resolved")} disabled={act.loading}><CheckCircle2 size={15} />Mark resolved</button></div>{act.error && <ErrorBox error={act.error} />}</div>
        ) : <div className="small">Resolved {fmtTime(a.resolved_at)}{a.note ? ` – ${a.note}` : ""}</div>}
      </div>
    </Modal>
  );
}

export default function Alerts() {
  const zones = useApi(getZones, []); const [f, setF] = useState({ status: "", risk_level: "", zone_id: "" }); const [off, setOff] = useState(0); const [sel, setSel] = useState(null);
  const params = { limit: PAGE, offset: off, ...(f.status && { status: f.status }), ...(f.risk_level && { risk_level: f.risk_level }), ...(f.zone_id && { zone_id: f.zone_id }) };
  const { data, error, loading, reload } = useApi(() => getAlerts(params), [f.status, f.risk_level, f.zone_id, off]);
  const set = (k) => (e) => { setF({ ...f, [k]: e.target.value }); setOff(0); };
  const changed = (a) => { setSel(a); reload(); };
  return (
    <>
      <div className="page-head"><div><h1>Alert Management</h1><p>Risk-based alerts with their supporting evidence and status history. Resolved alerts remain available as the alert history.</p></div></div>
      <ExperimentalBanner>Alerts are prototype outputs of an experimental model, not certified mine-safety warnings. Professional geotechnical review is required before any operational decision.</ExperimentalBanner>
      <Card title="Alerts" icon={<Bell size={17} />} flush actions={<div className="row">
        <select aria-label="Status filter" value={f.status} onChange={set("status")} style={{ width: "auto" }}><option value="">All statuses</option><option value="open">Open</option><option value="acknowledged">Acknowledged</option><option value="resolved">Resolved (history)</option></select>
        <select aria-label="Level filter" value={f.risk_level} onChange={set("risk_level")} style={{ width: "auto" }}><option value="">All levels</option><option>High</option><option>Moderate</option><option>Low</option></select>
        <select aria-label="Zone filter" value={f.zone_id} onChange={set("zone_id")} style={{ width: "auto" }}><option value="">All zones</option>{(zones.data?.items || []).map((z) => <option key={z.zone_id} value={z.zone_id}>{z.zone_id}</option>)}</select></div>}>
        {loading && !data ? <Loading /> : error ? <div style={{ padding: 12 }}><ErrorBox error={error} onRetry={reload} /></div> : data.items.length === 0 ? <EmptyState title="No alerts match" icon={<ShieldAlert size={34} />}>Alerts are raised when a zone is assessed as Moderate or High.</EmptyState> : (
          <>
            <div className="scroll-x"><table><thead><tr><th>Alert ID</th><th>Zone</th><th>Risk level</th><th>Time</th><th>Evidence</th><th>Status</th><th /></tr></thead><tbody>
              {data.items.map((a) => <tr key={a.alert_id}><td className="mono">{a.alert_code}</td><td><strong>{a.zone_id}</strong></td><td><RiskBadge level={a.risk_level} /></td><td className="small">{fmtTime(a.created_at)}{a.occurrences > 1 && <div className="muted">seen {a.occurrences}×</div>}</td>
                <td className="small">P(High) {a.evidence?.probabilities ? (a.evidence.probabilities.High * 100).toFixed(1) : "—"}% · slope {a.evidence?.features?.slope_deg ?? "—"}° · rain {a.evidence?.features?.rainfall_24h_mm ?? "—"} mm<div className="muted">{a.evidence?.input_source === "manual" ? "manual input" : "pipeline"}</div></td><td><span className={`tag ${a.status}`}>{a.status}</span></td>
                <td className="right"><button className="btn sm" onClick={() => setSel(a)} aria-label={`View ${a.alert_code}`}>Details</button></td></tr>)}</tbody></table></div>
            <div className="row" style={{ padding: "10px 16px" }}><span className="small muted">Showing {off + 1}–{off + data.count} of {data.total}</span><span className="spacer" /><button className="btn sm" disabled={off === 0} onClick={() => setOff(Math.max(0, off - PAGE))}>Previous</button><button className="btn sm" disabled={off + data.count >= data.total} onClick={() => setOff(off + PAGE)}>Next</button></div>
          </>)}
      </Card>
      {sel && <Detail key={sel.alert_id + sel.status} a={sel} onClose={() => setSel(null)} onChanged={changed} />}
    </>
  );
}
