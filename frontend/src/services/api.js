// Central API service: every network call in the app goes through this file (no scattered axios calls).
import axios from "axios";

export const API_BASE = (import.meta.env?.VITE_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
export const http = axios.create({ baseURL: API_BASE, timeout: 120000 });   // first YOLO call loads the model: allow time
export const assetUrl = (path) => (path ? (path.startsWith("http") ? path : `${API_BASE}${path}`) : null);
export const terrainMapUrl = (name) => `${API_BASE}/api/terrain/maps/${name}`;

/** Normalise any axios error into { status, kind, message, problems[] } so every page can render it the same way. */
export function apiError(e) {
  if (!e) return { status: 0, kind: "unknown", message: "Unknown error", problems: [] };
  if (e.normalized) return e.normalized;
  if (e.code === "ECONNABORTED") return { status: 0, kind: "timeout", message: "The request timed out.", problems: [] };
  if (!e.response) return { status: 0, kind: "network", message: `Cannot reach the backend at ${API_BASE}. Is it running (uvicorn app.main:app --port 8000)?`, problems: [] };
  const { status, data } = e.response;
  const d = data?.detail ?? data;
  let kind = "http", message = `Request failed (HTTP ${status})`, problems = [];
  if (typeof d === "string") message = d;
  else if (Array.isArray(d)) {                                   // FastAPI validation errors
    kind = "validation"; message = "Some inputs were rejected by the server.";
    problems = d.map((x) => `${(x.loc || []).filter((l) => l !== "body" && l !== "query").join(".") || "input"}: ${x.msg}`);
  } else if (d && typeof d === "object") {
    kind = d.status || "http"; message = d.detail || d.hint || message;
    if (Array.isArray(d.problems)) problems = d.problems;
  }
  return { status, kind, message, problems };
}

const call = async (promise) => {
  try { return (await promise).data; } catch (e) { const err = new Error(apiError(e).message); err.normalized = apiError(e); throw err; }
};

// ---- health / dashboard / zones ----
export const getConsistency = () => call(http.get("/api/system/consistency"));
export const getHealth = () => call(http.get("/api/health", { timeout: 8000 }));
export const getDashboard = () => call(http.get("/api/dashboard/summary"));
export const getZones = () => call(http.get("/api/zones"));
export const getZone = (id) => call(http.get(`/api/zones/${id}`));
// ---- detection ----
export const uploadImage = (file, zoneId) => {
  const fd = new FormData(); fd.append("file", file); if (zoneId) fd.append("zone_id", zoneId);
  return call(http.post("/api/detection/upload", fd));
};
export const predictDetection = (imageId, conf) => call(http.post("/api/detection/predict", conf == null ? { image_id: imageId } : { image_id: imageId, conf }));
export const getDetectionHistory = (params = {}) => call(http.get("/api/detection/history", { params }));
// ---- terrain ----
export const getTerrainInfo = () => call(http.get("/api/terrain/info"));
export const getTerrainZones = () => call(http.get("/api/terrain/zones"));
export const getSlope = (params) => call(http.get("/api/terrain/slope", { params }));
// ---- weather (all Open-Meteo access stays in the backend) ----
export const getWeather = (kind, params) => call(http.get(`/api/weather/${kind}`, { params, timeout: 30000 }));
export const getWeatherStatus = (probe = false) => call(http.get("/api/weather/status", { params: { probe }, timeout: 30000 }));
// ---- risk ----
export const predictRisk = (body) => call(http.post("/api/risk/predict", body, { timeout: 60000 }));
export const getRiskHistory = (params = {}) => call(http.get("/api/risk/history", { params }));
export const getRiskModel = () => call(http.get("/api/risk/model"));
// ---- alerts ----
export const getAlerts = (params = {}) => call(http.get("/api/alerts", { params }));
export const getAlert = (id) => call(http.get(`/api/alerts/${id}`));
export const updateAlert = (id, status, note) => call(http.patch(`/api/alerts/${id}`, { status, note: note || null }));
// ---- reports ----
export const getReports = (params = {}) => call(http.get("/api/reports", { params }));
export const getReport = (id) => call(http.get(`/api/reports/${id}`));
export const generateReport = (body) => call(http.post("/api/reports/generate", body));
export async function downloadReport(id, format) {
  try {
    const r = await http.get(`/api/reports/${id}/download`, { params: { format }, responseType: "blob" });
    const cd = r.headers?.["content-disposition"] || ""; const name = /filename="?([^";]+)"?/.exec(cd)?.[1] || `report-${id}.${format}`;
    const url = URL.createObjectURL(r.data); const a = document.createElement("a"); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
    return name;
  } catch (e) { const err = new Error(apiError(e).message); err.normalized = apiError(e); throw err; }
}
