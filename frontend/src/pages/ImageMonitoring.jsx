import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Activity, ImagePlus, ScanSearch, UploadCloud } from "lucide-react";
import { assetUrl, getDetectionHistory, getZones, predictDetection, predictRisk, uploadImage } from "../services/api";
import { useApi, useAction } from "../hooks/useApi";
import { apiError } from "../services/api";
import { Card, EmptyState, ErrorBox, ExperimentalBanner, Field, Loading, Notice, RiskBadge, ProbBar } from "../components/ui";
import { CLASS_COLORS, fmtNum, fmtTime, validateImageFile } from "../utils/format";

export default function ImageMonitoring() {
  const zones = useApi(getZones, []); const history = useApi(() => getDetectionHistory({ limit: 8 }), []);
  const [file, setFile] = useState(null); const [preview, setPreview] = useState(null); const [zoneId, setZoneId] = useState(""); const [conf, setConf] = useState(0.25);
  const [fileError, setFileError] = useState(null); const [stage, setStage] = useState("idle"); const [result, setResult] = useState(null); const [runError, setRunError] = useState(null);
  const risk = useAction(predictRisk);

  useEffect(() => { if (!file) { setPreview(null); return undefined; } const u = URL.createObjectURL(file); setPreview(u); return () => URL.revokeObjectURL(u); }, [file]);

  function onPick(e) {
    const f = e.target.files?.[0] || null; setResult(null); setRunError(null); risk.reset();
    const err = f ? validateImageFile(f) : null; setFileError(err); setFile(err ? null : f);
  }
  async function run(ev) {
    ev.preventDefault(); const err = validateImageFile(file); if (err) { setFileError(err); return; }
    setRunError(null); setResult(null); risk.reset();
    try {
      setStage("uploading"); const up = await uploadImage(file, zoneId || null);
      setStage("detecting"); const det = await predictDetection(up.image_id, Number(conf) === 0.25 ? null : Number(conf));
      setResult(det); history.reload();
    } catch (e) { setRunError(apiError(e)); } finally { setStage("idle"); }
  }
  const busy = stage !== "idle";
  const sorted = useMemo(() => (result ? [...result.detections].sort((a, b) => b.confidence - a.confidence) : []), [result]);

  return (
    <>
      <div className="page-head"><div><h1>Image Monitoring</h1><p>Upload a drone or slope photo, run the YOLOv8 detector and view the detected cracks, loose rocks and rockfalls with confidence scores.</p></div></div>
      <ExperimentalBanner>Detector test mAP50 is about 0.16 and the crack class was not learned. Results are indicative only. No live drone stream is connected: this page analyses uploaded still images.</ExperimentalBanner>
      <div className="grid g-main">
        <div className="stack">
          <Card title="1. Choose an image" icon={<ImagePlus size={17} />}>
            <form onSubmit={run} className="stack" aria-label="detection form">
              <label className="dropzone"><UploadCloud size={30} /><div><strong>Click to choose a JPEG or PNG</strong> (max 10 MB)</div>
                <input type="file" accept="image/jpeg,image/png" onChange={onPick} aria-label="Choose image" style={{ display: "block", margin: "10px auto 0" }} /></label>
              {fileError && <Notice kind="error">{fileError}</Notice>}
              {preview && <img src={preview} alt="Selected upload preview" className="preview-img" />}
              <div className="grid g2">
                <Field label="Monitoring zone" hint="Select a zone to use this image for that zone's risk assessment.">
                  <select value={zoneId} onChange={(e) => setZoneId(e.target.value)} aria-label="Monitoring zone"><option value="">No zone (detection only)</option>{(zones.data?.items || []).map((z) => <option key={z.zone_id} value={z.zone_id}>{z.zone_id} – {z.name}</option>)}</select>
                </Field>
                <Field label={`Confidence threshold: ${Number(conf).toFixed(2)}`} hint={Number(conf) < 0.25 ? "Below 0.25: more boxes are shown, but risk analysis still only uses detections ≥ 0.25." : "0.25 is the value the risk model was defined with."}>
                  <input type="range" min="0.05" max="0.9" step="0.05" value={conf} onChange={(e) => setConf(e.target.value)} aria-label="Confidence threshold" />
                </Field>
              </div>
              <div className="row"><button className="btn primary" type="submit" disabled={busy || !file}><ScanSearch size={16} />{busy ? (stage === "uploading" ? "Uploading…" : "Running detection…") : "Upload & run detection"}</button>{busy && <span className="muted small">The first run loads the model and can take a while.</span>}</div>
            </form>
          </Card>
          {runError && <ErrorBox error={runError} />}
          {busy && <Loading label={stage === "uploading" ? "Uploading image…" : "Running YOLOv8 inference…"} />}
          {result && (
            <Card title={`2. Detection result #${result.detection_id}`} icon={<ScanSearch size={17} />}>
              <div className="stack">
                <img src={assetUrl(result.annotated_url)} alt="Image with detected objects outlined" className="preview-img" />
                <div className="legend">{Object.entries(CLASS_COLORS).map(([k, c]) => <span key={k}><i style={{ background: c }} />{k.replace("_", " ")}</span>)}</div>
                <div className="grid g4">
                  {["rockfall", "loose_rock", "crack"].map((k) => <div className="metric" key={k}><div className="v">{result.counts[k]}</div><div className="l">{k.replace("_", " ")} detections (conf ≥ {result.conf_threshold})</div></div>)}
                  <div className="metric"><div className="v">{fmtNum(result.avg_confidence, 2)}</div><div className="l">mean confidence ({result.n_detections} {result.n_detections === 1 ? "box" : "boxes"})</div></div>
                </div>
                {result.feature_note && <Notice kind="warn" title="Threshold note">{result.feature_note} Counts used for risk: rockfall {result.counts_at_feature_threshold.rockfall}, loose rock {result.counts_at_feature_threshold.loose_rock}, crack {result.counts_at_feature_threshold.crack}.</Notice>}
                <div className="small muted">Model: {result.model_name} · inference {fmtNum(result.inference_ms, 0)} ms · image {result.image_size?.join("×")} px. {result.notice}</div>
                {result.n_detections === 0 ? <EmptyState title="No objects detected at this threshold" /> : (
                  <div className="scroll-y"><table><thead><tr><th>#</th><th>Class</th><th>Confidence</th><th>Box (x1, y1, x2, y2)</th></tr></thead><tbody>
                    {sorted.slice(0, 200).map((d, i) => <tr key={i}><td>{i + 1}</td><td><span className="tag" style={{ background: CLASS_COLORS[d.class_name] + "22", color: CLASS_COLORS[d.class_name] }}>{d.class_name}</span></td><td>{d.confidence.toFixed(3)}</td><td className="mono">{d.bbox_xyxy.map((v) => Math.round(v)).join(", ")}</td></tr>)}</tbody></table>{sorted.length > 200 && <div className="small muted" style={{ padding: 8 }}>Showing the 200 most confident of {sorted.length} boxes.</div>}</div>
                )}
                {result.zone_id ? (
                  <div className="row"><button className="btn dark" onClick={() => risk.run({ zone_id: result.zone_id, mode: "pipeline", detection_id: result.detection_id })} disabled={risk.loading}><Activity size={16} />{risk.loading ? "Assessing…" : `Assess risk for zone ${result.zone_id}`}</button><span className="small muted">Uses this detection + zone terrain + live Open-Meteo weather.</span></div>
                ) : <Notice kind="info">This image has no zone, so it cannot be used for a zone risk assessment.</Notice>}
                {risk.error && <ErrorBox error={risk.error} />}
                {risk.data && <Notice kind="ok" title={`Zone ${risk.data.zone_id}: ${risk.data.risk_class} risk (experimental)`}><div style={{ marginTop: 6 }}><ProbBar probabilities={risk.data.probabilities} /></div>{risk.data.out_of_training_range?.length > 0 && <div className="small" style={{ marginTop: 6 }}>Warning: {risk.data.out_of_training_range.map((o) => `${o.feature}=${o.value} is outside the training range`).join("; ")}.</div>}{risk.data.alert && <div className="small" style={{ marginTop: 6 }}>Alert {risk.data.alert.alert_code} ({risk.data.alert.status}). <Link to="/alerts">View alerts</Link></div>}<div className="small" style={{ marginTop: 6 }}><Link to="/risk">Open Risk Analysis</Link></div></Notice>}
              </div>
            </Card>
          )}
        </div>
        <Card title="Prediction history" icon={<ScanSearch size={17} />} flush>
          {history.loading && !history.data ? <Loading /> : history.error ? <div style={{ padding: 12 }}><ErrorBox error={history.error} onRetry={history.reload} /></div> :
            history.data.items.length === 0 ? <EmptyState title="No predictions yet">Results appear here after you run a detection.</EmptyState> : (
              <div className="scroll-y" style={{ maxHeight: 640 }}>{history.data.items.map((h) => (
                <div key={h.detection_id} style={{ padding: "10px 16px", borderBottom: "1px solid #eef0f2" }}>
                  <div className="row"><strong>#{h.detection_id}</strong><span className="tag">{h.zone_id || "no zone"}</span><span className="spacer" /><span className="small muted">{fmtTime(h.created_at)}</span></div>
                  <div className="small">rockfall {h.counts.rockfall} · loose rock {h.counts.loose_rock} · crack {h.counts.crack} · conf ≥ {h.conf_threshold}</div>
                  <a className="small" href={assetUrl(h.annotated_url)} target="_blank" rel="noreferrer">View annotated image</a>
                </div>))}</div>)}
        </Card>
      </div>
    </>
  );
}
