import { AlertTriangle, CheckCircle2, Info, Inbox, ShieldAlert, X } from "lucide-react";
import { ResponsiveContainer } from "recharts";
import { RISK_COLORS } from "../utils/format";

export function Card({ title, icon, actions, children, flush = false, className = "" }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <div className="card-head">{icon}<h2>{title}</h2>{actions}</div>
      )}
      <div className={`card-body ${flush ? "flush" : ""}`}>{children}</div>
    </section>
  );
}
export function Stat({ icon, value, label, accent }) {
  return (
    <div className={`card stat ${accent ? `accent-${accent}` : ""}`}>
      <div className="stat-icon">{icon}</div>
      <div><div className="stat-value">{value}</div><div className="stat-label">{label}</div></div>
    </div>
  );
}
export function Loading({ label = "Loading…" }) { return <div className="loading" role="status"><span className="spinner" />{label}</div>; }
export function EmptyState({ title, children, icon }) {
  return <div className="empty">{icon || <Inbox size={34} />}<div><strong>{title}</strong></div>{children && <div className="small">{children}</div>}</div>;
}
export function Notice({ kind = "info", title, children }) {
  const Icon = { error: ShieldAlert, warn: AlertTriangle, info: Info, ok: CheckCircle2 }[kind];
  return <div className={`alert-box ${kind}`} role={kind === "error" ? "alert" : "status"}><Icon size={18} /><div>{title && <strong>{title}</strong>}{title && children ? <div>{children}</div> : children}</div></div>;
}
/** Renders a normalised API error (see apiError) with actionable hints. */
export function ErrorBox({ error, onRetry }) {
  if (!error) return null;
  const hints = {
    network: "Start the backend and check the address in frontend/.env (VITE_API_BASE_URL).",
    model_unavailable: "The model is not available on the server: place best.pt at ml/yolo/weights and run `pip install ultralytics` in the backend environment.",
    unavailable: "An external service (Open-Meteo) could not be reached. No values are shown or stored when it is down.",
    insufficient_inputs: "Required inputs are missing or stale. Nothing is assumed or filled in.",
    database_unavailable: "PostgreSQL is not configured. Set DATABASE_URL in backend/.env and restart the backend.",
  };
  return (
    <Notice kind="error" title={error.message}>
      {error.problems?.length > 0 && <ul>{error.problems.map((p, i) => <li key={i}>{p}</li>)}</ul>}
      {hints[error.kind] && <div className="small" style={{ marginTop: 4 }}>{hints[error.kind]}</div>}
      {onRetry && <div style={{ marginTop: 8 }}><button className="btn sm" onClick={onRetry}>Try again</button></div>}
    </Notice>
  );
}
export function RiskBadge({ level }) {
  const cls = ["Low", "Moderate", "High"].includes(level) ? level : "none";
  return <span className={`badge ${cls}`}>{level ? (cls === "none" ? level : `${level} risk`) : "—"}</span>;
}
export function ExperimentalBanner({ children }) {
  return <div className="banner" role="note"><ShieldAlert size={18} /><span><strong>EXPERIMENTAL PROTOTYPE.</strong> {children || "Not a certified mine-safety system. Models are weak or trained on synthetic labels; professional geotechnical review is required before any operational use."}</span></div>;
}
export function OpenMeteoAttribution() { return <span className="attr">Weather data by <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo.com</a> (CC BY 4.0)</span>; }
export function Field({ label, hint, error, children }) { return <label className="field">{label}{children}{hint && !error && <span className="hint">{hint}</span>}{error && <span className="err" role="alert">{error}</span>}</label>; }
export function Modal({ title, onClose, children }) {
  return (
    <div className="modal-back" onClick={onClose} role="presentation">
      <div className="modal" role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}>
        <div className="modal-head"><h2 style={{ flex: 1 }}>{title}</h2><button className="btn sm" onClick={onClose} aria-label="Close"><X size={16} /></button></div>
        <div style={{ padding: 18 }}>{children}</div>
      </div>
    </div>
  );
}
export function ProbBar({ probabilities }) {
  const order = ["Low", "Moderate", "High"];
  return (
    <div>
      <div className="prob-bar" aria-label="class probabilities">{order.map((k) => <span key={k} style={{ width: `${(probabilities?.[k] || 0) * 100}%`, background: RISK_COLORS[k] }} title={`${k}: ${((probabilities?.[k] || 0) * 100).toFixed(1)}%`} />)}</div>
      <div className="legend" style={{ marginTop: 6 }}>{order.map((k) => <span key={k}><i style={{ background: RISK_COLORS[k] }} />{k} {((probabilities?.[k] || 0) * 100).toFixed(1)}%</span>)}</div>
    </div>
  );
}
/** Recharts container that also renders in test environments (initialDimension). */
export function Chart({ height = 240, children }) {
  return <ResponsiveContainer width="100%" height={height} initialDimension={{ width: 600, height }}>{children}</ResponsiveContainer>;
}
