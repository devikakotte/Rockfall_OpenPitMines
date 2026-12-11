import { useState } from "react";
import { Download, Eye, FilePlus2, FileText } from "lucide-react";
import { downloadReport, generateReport, getReport, getReports, getZones } from "../services/api";
import { useAction, useApi } from "../hooks/useApi";
import { apiError } from "../services/api";
import { Card, EmptyState, ErrorBox, ExperimentalBanner, Field, Loading, Modal, Notice } from "../components/ui";
import { fmtTime } from "../utils/format";

const TYPES = [["detection", "Detection report"], ["zone_risk", "Zone-wise risk report"], ["weather_summary", "Weather summary"], ["alert_history", "Alert history"], ["model_evaluation", "Model evaluation report"]];

function Preview({ id, onClose }) {
  const { data, error, loading } = useApi(() => getReport(id), [id]);
  return (
    <Modal title={data ? `${data.title} – ${data.report_code}` : "Report"} onClose={onClose}>
      {loading ? <Loading /> : error ? <ErrorBox error={error} /> : (
        <div className="stack">
          {data.content.notes.map((n, i) => <Notice key={i} kind={i === 0 ? "warn" : "info"}>{n}</Notice>)}
          {Object.keys(data.content.summary || {}).length > 0 && <dl className="kv">{Object.entries(data.content.summary).map(([k, v]) => [<dt key={k + "k"}>{k}</dt>, <dd key={k + "v"}>{String(v)}</dd>])}</dl>}
          {data.content.rows.length === 0 ? <EmptyState title="No records for this report" /> : <div className="scroll-x scroll-y"><table><thead><tr>{data.content.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead><tbody>{data.content.rows.slice(0, 300).map((r, i) => <tr key={i}>{data.content.columns.map((c) => <td key={c} className="small">{r[c] === null || r[c] === undefined ? "—" : String(r[c])}</td>)}</tr>)}</tbody></table></div>}
        </div>)}
    </Modal>
  );
}

export default function Reports() {
  const zones = useApi(getZones, []); const list = useApi(() => getReports({ limit: 50 }), []);
  const [form, setForm] = useState({ report_type: "zone_risk", zone_id: "", start: "", end: "" }); const [formErr, setFormErr] = useState(null);
  const gen = useAction(generateReport); const [view, setView] = useState(null); const [dlErr, setDlErr] = useState(null); const [busy, setBusy] = useState(null);

  async function submit(e) {
    e.preventDefault();
    if (form.start && form.end && form.start > form.end) { setFormErr("Start date must be on or before the end date."); return; }
    setFormErr(null);
    const body = { report_type: form.report_type, ...(form.zone_id && { zone_id: form.zone_id }), ...(form.start && { start: `${form.start}T00:00:00Z` }), ...(form.end && { end: `${form.end}T23:59:59Z` }) };
    const r = await gen.run(body); if (r) { list.reload(); setView(r.report_id); }
  }
  async function dl(id, format) { setDlErr(null); setBusy(`${id}-${format}`); try { await downloadReport(id, format); } catch (e) { setDlErr(apiError(e)); } finally { setBusy(null); } }
  const needsRange = ["detection", "weather_summary", "alert_history"].includes(form.report_type);

  return (
    <>
      <div className="page-head"><div><h1>Reports</h1><p>Generate and download detection, zone risk, weather, alert and model-evaluation reports as CSV, JSON or Markdown.</p></div></div>
      <ExperimentalBanner>Reports contain outputs of experimental models and synthetic-label risk classes. They are not certified safety documents.</ExperimentalBanner>
      <div className="grid g-main">
        <Card title="Generated reports" icon={<FileText size={17} />} flush>
          {dlErr && <div style={{ padding: 12 }}><ErrorBox error={dlErr} /></div>}
          {list.loading && !list.data ? <Loading /> : list.error ? <div style={{ padding: 12 }}><ErrorBox error={list.error} onRetry={list.reload} /></div> : list.data.items.length === 0 ? <EmptyState title="No reports yet">Use the form to generate your first report.</EmptyState> : (
            <div className="scroll-x"><table><thead><tr><th>Report</th><th>Type</th><th>Created</th><th>Rows</th><th>Download</th></tr></thead><tbody>
              {list.data.items.map((r) => <tr key={r.report_id}><td><strong>{r.title}</strong><div className="mono muted">{r.report_code}</div></td><td><span className="tag">{r.report_type}</span></td><td className="small">{fmtTime(r.created_at)}</td><td>{r.n_rows}</td>
                <td><div className="row"><button className="btn sm" onClick={() => setView(r.report_id)} aria-label={`Preview ${r.report_code}`}><Eye size={13} />View</button>{["csv", "json", "md"].map((f) => <button key={f} className="btn sm" disabled={busy === `${r.report_id}-${f}`} onClick={() => dl(r.report_id, f)} aria-label={`Download ${r.report_code} as ${f}`}><Download size={13} />{f.toUpperCase()}</button>)}</div></td></tr>)}</tbody></table></div>)}
        </Card>
        <Card title="Generate a report" icon={<FilePlus2 size={17} />}>
          <form onSubmit={submit} className="stack" aria-label="report form">
            <Field label="Report type"><select value={form.report_type} onChange={(e) => setForm({ ...form, report_type: e.target.value })} aria-label="Report type">{TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
            {form.report_type !== "model_evaluation" && form.report_type !== "zone_risk" && <Field label="Zone (optional)"><select value={form.zone_id} onChange={(e) => setForm({ ...form, zone_id: e.target.value })} aria-label="Report zone"><option value="">All zones</option>{(zones.data?.items || []).map((z) => <option key={z.zone_id} value={z.zone_id}>{z.zone_id} – {z.name}</option>)}</select></Field>}
            {needsRange && <div className="grid g2"><Field label="From (optional)"><input type="date" value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} aria-label="Report from date" /></Field><Field label="To (optional)"><input type="date" value={form.end} onChange={(e) => setForm({ ...form, end: e.target.value })} aria-label="Report to date" /></Field></div>}
            {formErr && <Notice kind="error">{formErr}</Notice>}{gen.error && <ErrorBox error={gen.error} />}
            <div><button className="btn primary" type="submit" disabled={gen.loading}><FilePlus2 size={15} />{gen.loading ? "Generating…" : "Generate report"}</button></div>
            <div className="small muted">Default period for dated reports: last 30 days. Weather summaries only include observations already stored from Open-Meteo.</div>
          </form>
        </Card>
      </div>
      {view && <Preview id={view} onClose={() => setView(null)} />}
    </>
  );
}
