import { Fragment, useEffect, useMemo, useState } from "react";
import { Activity, Brain, History, ListChecks, Play } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, Tooltip, XAxis, YAxis } from "recharts";
import { getRiskHistory, getRiskModel, getZones, predictRisk } from "../services/api";
import { useAction, useApi } from "../hooks/useApi";
import { Card, Chart, EmptyState, ErrorBox, ExperimentalBanner, Field, Loading, Notice, ProbBar, RiskBadge, Stat } from "../components/ui";
import { FEATURES, RISK_COLORS, fmtNum, fmtTime, pct, validateFeatureForm } from "../utils/format";

const DEFAULTS = { crack_count: "0", loose_rock_count: "1", rockfall_count: "3", avg_confidence: "0.45", elevation_m: "84", slope_deg: "11", rainfall_24h_mm: "5", temperature_c: "30", relative_humidity_pct: "60", wind_speed_kmh: "8" };

function ResultCard({ r, title }) {
  return (
    <Card title={title} icon={<Activity size={17} />}>
      <div className="stack">
        <div className="row"><RiskBadge level={r.risk_class} /><span className="tag">{r.input_source === "manual" ? "manual what-if input" : "pipeline: detection + terrain + live weather"}</span><span className="small muted">{fmtTime(r.created_at)}</span></div>
        <ProbBar probabilities={r.probabilities} />
        <div><h3>Feature values used</h3><div className="grid g2" style={{ marginTop: 6 }}><dl className="kv">{FEATURES.slice(0, 5).map((f) => <Fragment key={f.key}><dt>{f.label}</dt><dd>{fmtNum(r.features_used[f.key], f.int ? 0 : 2)} <span className="muted small">{f.unit}</span></dd></Fragment>)}</dl><dl className="kv">{FEATURES.slice(5).map((f) => <Fragment key={f.key}><dt>{f.label}</dt><dd>{fmtNum(r.features_used[f.key], 2)} <span className="muted small">{f.unit}</span></dd></Fragment>)}</dl></div></div>
        <div><h3>Risk explanation (from available evidence)</h3><p style={{ margin: "4px 0" }}>{r.explanation}</p>{r.top_contributing_factors?.length > 0 && <ul style={{ margin: "4px 0 0 16px", padding: 0 }}>{r.top_contributing_factors.map((t) => <li key={t.feature}><code>{t.feature}</code> = {t.value} (pushes toward this class, +{t.contribution_log_odds})</li>)}</ul>}</div>
        {r.out_of_training_range?.length > 0 && <Notice kind="warn" title="Outside the training range">{r.out_of_training_range.map((o) => `${o.feature} = ${o.value} (trained on ${o.training_min}–${o.training_max})`).join("; ")}. The model is extrapolating; treat this result with extra caution.</Notice>}
        {r.alert && <Notice kind="info">Alert <code>{r.alert.alert_code}</code> — {r.alert_deduplicated ? "an existing open alert for this zone was updated" : "new alert raised"} ({r.alert.status}).</Notice>}
        <div className="small muted">{r.model_status}</div>
      </div>
    </Card>
  );
}

export default function RiskAnalysis() {
  const zones = useApi(getZones, []); const model = useApi(getRiskModel, []);
  const [hz, setHz] = useState(""); const hist = useApi(() => getRiskHistory({ limit: 15, ...(hz ? { zone_id: hz } : {}) }), [hz]);
  const [form, setForm] = useState(DEFAULTS); const [formZone, setFormZone] = useState(""); const [errs, setErrs] = useState({});
  const pipeline = useAction(predictRisk); const manual = useAction(predictRisk); const [busyZone, setBusyZone] = useState(null);

  useEffect(() => { if (!formZone || !zones.data) return; const z = zones.data.items.find((x) => x.zone_id === formZone); if (z) setForm((f) => ({ ...f, elevation_m: String(z.elevation_mean_m ?? f.elevation_m), slope_deg: String(z.slope_mean_deg ?? f.slope_deg) })); }, [formZone, zones.data]);

  const items = zones.data?.items || [];
  const counts = useMemo(() => { const c = { Low: 0, Moderate: 0, High: 0, "Not assessed": 0 }; items.forEach((z) => { c[z.risk_class] = (c[z.risk_class] || 0) + 1; }); return c; }, [items]);
  const importance = useMemo(() => { const p = model.data?.feature_importance?.permutation_macro_f1_drop; return p ? Object.entries(p).map(([k, v]) => ({ feature: k, value: Math.max(v.mean, 0) })).sort((a, b) => b.value - a.value) : []; }, [model.data]);

  async function assess(zoneId) { setBusyZone(zoneId); await pipeline.run({ zone_id: zoneId, mode: "pipeline" }); setBusyZone(null); zones.reload(); hist.reload(); }
  async function submitManual(e) {
    e.preventDefault(); if (!formZone) { setErrs({ _zone: "Choose a zone" }); return; }
    const v = validateFeatureForm(form); setErrs(v.errors); if (!v.ok) return;
    const r = await manual.run({ zone_id: formZone, mode: "manual", features: v.values }); if (r) { zones.reload(); hist.reload(); }
  }

  return (
    <>
      <div className="page-head"><div><h1>Risk Analysis</h1><p>Zone-wise risk classification from the XGBoost model, with the feature values and evidence behind each result.</p></div></div>
      <ExperimentalBanner>The risk model is trained on SYNTHETIC rule-derived labels. Its scores show it reproduces that rule, not real-world accuracy. Never use these results as safety decisions.</ExperimentalBanner>
      <div className="grid g4" style={{ marginBottom: 16 }}>
        <Stat value={counts.Low} label="Low-risk zones" accent="low" icon={<Activity size={20} />} /><Stat value={counts.Moderate} label="Moderate-risk zones" accent="mod" icon={<Activity size={20} />} />
        <Stat value={counts.High} label="High-risk zones" accent="high" icon={<Activity size={20} />} /><Stat value={counts["Not assessed"]} label="Not assessed" icon={<Activity size={20} />} />
      </div>
      <div className="stack">
        <Card title="Zone-wise risk classification" icon={<ListChecks size={17} />} flush>
          {zones.loading && !zones.data ? <Loading /> : zones.error ? <div style={{ padding: 12 }}><ErrorBox error={zones.error} onRetry={zones.reload} /></div> : (
            <div className="scroll-x"><table><thead><tr><th>Zone</th><th>Risk</th><th>P(Low / Mod / High)</th><th>Elevation</th><th>Slope</th><th>Last assessed</th><th>Source</th><th /></tr></thead><tbody>
              {items.map((z) => <tr key={z.zone_id}><td><strong>{z.zone_id}</strong> <span className="muted small">{z.name}</span></td><td><RiskBadge level={z.risk_class === "Not assessed" ? "Not assessed" : z.risk_class} /></td>
                <td className="small">{z.latest_risk ? ["Low", "Moderate", "High"].map((k) => pct(z.latest_risk.probabilities[k])).join(" / ") : "—"}</td><td>{fmtNum(z.elevation_mean_m)} m</td><td>{fmtNum(z.slope_mean_deg)}°</td>
                <td className="small">{z.latest_risk ? fmtTime(z.latest_risk.created_at) : "—"}</td><td className="small">{z.latest_risk?.input_source || "—"}</td>
                <td className="right"><button className="btn sm" onClick={() => assess(z.zone_id)} disabled={busyZone !== null} aria-label={`Assess ${z.zone_id}`}><Play size={13} />{busyZone === z.zone_id ? "Assessing…" : "Assess"}</button></td></tr>)}</tbody></table></div>)}
          <div style={{ padding: "8px 16px" }} className="small muted">“Assess” uses the zone’s latest image analysis (≤ 24 h old), its DEM terrain and live Open-Meteo weather. If an input is missing, nothing is predicted.</div>
        </Card>
        {pipeline.error && <ErrorBox error={pipeline.error} />}
        {pipeline.data && <ResultCard r={pipeline.data} title={`Assessment result – zone ${pipeline.data.zone_id}`} />}
        <div className="grid g2">
          <Card title="What-if analysis (manual inputs)" icon={<Brain size={17} />}>
            <form onSubmit={submitManual} className="stack" aria-label="manual risk form" noValidate>
              <Field label="Zone" error={errs._zone}><select value={formZone} onChange={(e) => setFormZone(e.target.value)} aria-label="Zone for manual analysis" className={errs._zone ? "invalid" : ""}><option value="">Select a zone…</option>{items.map((z) => <option key={z.zone_id} value={z.zone_id}>{z.zone_id} – {z.name}</option>)}</select></Field>
              <div className="grid g2">{FEATURES.map((f) => <Field key={f.key} label={`${f.label} (${f.unit})`} hint={f.hint} error={errs[f.key]}><input type="number" step={f.step || (f.int ? 1 : "any")} value={form[f.key]} onChange={(e) => setForm({ ...form, [f.key]: e.target.value })} aria-label={f.label} className={errs[f.key] ? "invalid" : ""} /></Field>)}</div>
              <Notice kind="info">Manual values are hypothetical inputs, not measurements. The result is recorded as “manual” and may raise an alert.</Notice>
              <div><button className="btn primary" type="submit" disabled={manual.loading}><Play size={15} />{manual.loading ? "Predicting…" : "Run what-if prediction"}</button></div>
              {manual.error && <ErrorBox error={manual.error} />}
            </form>
          </Card>
          {manual.data ? <ResultCard r={manual.data} title="What-if result" /> : <Card title="What-if result" icon={<Activity size={17} />}><EmptyState title="No what-if result yet">Fill in the form and press “Run what-if prediction”.</EmptyState></Card>}
        </div>
        <div className="grid g2">
          <Card title="Feature importance (experimental model)" icon={<Brain size={17} />}>
            {model.loading && !model.data ? <Loading /> : model.error ? <ErrorBox error={model.error} onRetry={model.reload} /> : (
              <>
                <Notice kind="warn">{model.data.evaluation_WARNING || model.data.disclaimer}</Notice>
                {importance.length > 0 ? <Chart height={300}><BarChart data={importance} layout="vertical" margin={{ left: 70 }}><CartesianGrid strokeDasharray="3 3" horizontal={false} /><XAxis type="number" fontSize={11} /><YAxis type="category" dataKey="feature" fontSize={11} width={150} /><Tooltip /><Bar dataKey="value" name="macro-F1 drop">{importance.map((x) => <Cell key={x.feature} fill="#c0504d" />)}</Bar></BarChart></Chart> : <EmptyState title="No importance data" />}
                <div className="small muted">Importance mirrors the synthetic labelling rule (elevation and temperature have zero weight by design). Test agreement with the rule: {pct(model.data.test_metrics_vs_synthetic_labels?.accuracy)} (not real-world accuracy).</div>
              </>)}
          </Card>
          <Card title="Risk history" icon={<History size={17} />} flush actions={<select value={hz} onChange={(e) => setHz(e.target.value)} aria-label="History zone filter" style={{ width: "auto" }}><option value="">All zones</option>{items.map((z) => <option key={z.zone_id} value={z.zone_id}>{z.zone_id}</option>)}</select>}>
            {hist.loading && !hist.data ? <Loading /> : hist.error ? <div style={{ padding: 12 }}><ErrorBox error={hist.error} onRetry={hist.reload} /></div> : hist.data.items.length === 0 ? <EmptyState title="No predictions recorded yet" /> : (
              <div className="scroll-y"><table><thead><tr><th>Time</th><th>Zone</th><th>Risk</th><th>P(High)</th><th>Source</th></tr></thead><tbody>{hist.data.items.map((h) => <tr key={h.prediction_id}><td className="small">{fmtTime(h.created_at)}</td><td>{h.zone_id}</td><td><RiskBadge level={h.risk_class} /></td><td>{pct(h.probabilities.High)}</td><td className="small">{h.input_source}</td></tr>)}</tbody></table></div>)}
          </Card>
        </div>
      </div>
    </>
  );
}
