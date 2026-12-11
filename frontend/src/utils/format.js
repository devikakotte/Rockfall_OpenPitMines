export const RISK_COLORS = { Low: "#2e9e5b", Moderate: "#e8a317", High: "#d64545", "Not assessed": "#8b949e" };
export const RISK_ORDER = ["Low", "Moderate", "High", "Not assessed"];
export const CLASS_COLORS = { crack: "#e53935", loose_rock: "#fb8c00", rockfall: "#1e88e5" };

export const fmtNum = (v, d = 1) => (v === null || v === undefined || Number.isNaN(v) ? "—" : Number(v).toFixed(d));
// Unambiguous date format (e.g. "01 Nov 2026, 03:24 am") so 11/1/2026 can never be read as 11 January.
export function fmtTime(iso) { if (!iso) return "—"; const d = new Date(iso); return Number.isNaN(d.getTime()) ? "—" : d.toLocaleString(undefined, { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }); }
export function fmtUtc(iso) { if (!iso) return "—"; const d = new Date(iso); return Number.isNaN(d.getTime()) ? "—" : d.toISOString().replace("T", " ").slice(0, 16) + " UTC"; }
export const pct = (p) => (p === null || p === undefined ? "—" : `${(p * 100).toFixed(1)}%`);
export const ymd = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };

// ---- model feature definitions / client-side validation (mirrors backend hard ranges; the server re-validates) ----
export const FEATURES = [
  { key: "crack_count", label: "Crack detections", unit: "count", int: true, min: 0, max: 1000, hint: "YOLO 'crack' boxes (conf ≥ 0.25) in the analysed image" },
  { key: "loose_rock_count", label: "Loose-rock detections", unit: "count", int: true, min: 0, max: 1000, hint: "YOLO 'loose_rock' boxes (conf ≥ 0.25)" },
  { key: "rockfall_count", label: "Rockfall detections", unit: "count", int: true, min: 0, max: 1000, hint: "YOLO 'rockfall' boxes (conf ≥ 0.25)" },
  { key: "avg_confidence", label: "Mean detection confidence", unit: "0–1", min: 0, max: 1, step: 0.01, hint: "0 only when there are no detections" },
  { key: "elevation_m", label: "Elevation", unit: "m", min: -100, max: 9000, hint: "Zone mean DEM elevation" },
  { key: "slope_deg", label: "Slope", unit: "°", min: 0, max: 90, hint: "Zone mean slope (30 m DSM, smoothed)" },
  { key: "rainfall_24h_mm", label: "Rainfall (24 h)", unit: "mm", min: 0, max: 1000, hint: "Sum of hourly precipitation over 24 h" },
  { key: "temperature_c", label: "Temperature (2 m)", unit: "°C", min: -90, max: 60 },
  { key: "relative_humidity_pct", label: "Relative humidity (2 m)", unit: "%", min: 0, max: 100 },
  { key: "wind_speed_kmh", label: "Wind speed (10 m)", unit: "km/h", min: 0, max: 400 },
];

export function validateFeatureForm(values) {
  const errors = {}; const nums = {};
  for (const f of FEATURES) {
    const raw = values[f.key];
    if (raw === "" || raw === undefined || raw === null) { errors[f.key] = "Required"; continue; }
    const v = Number(raw);
    if (!Number.isFinite(v)) { errors[f.key] = "Must be a number"; continue; }
    if (f.int && !Number.isInteger(v)) { errors[f.key] = "Must be a whole number"; continue; }
    if (v < f.min || v > f.max) { errors[f.key] = `Must be between ${f.min} and ${f.max}`; continue; }
    nums[f.key] = v;
  }
  if (!errors.avg_confidence && !errors.crack_count && !errors.loose_rock_count && !errors.rockfall_count) {
    const total = nums.crack_count + nums.loose_rock_count + nums.rockfall_count;
    if (total === 0 && nums.avg_confidence !== 0) errors.avg_confidence = "Must be 0 when there are no detections";
    if (total > 0 && nums.avg_confidence === 0) errors.avg_confidence = "Must be above 0 when detections exist";
  }
  return { errors, values: nums, ok: Object.keys(errors).length === 0 };
}

export function validateImageFile(file, maxMb = 10) {
  if (!file) return "Choose an image first.";
  if (!["image/jpeg", "image/png"].includes(file.type)) return "Only JPEG or PNG images are accepted.";
  if (file.size === 0) return "The file is empty.";
  if (file.size > maxMb * 1024 * 1024) return `File is larger than ${maxMb} MB.`;
  return null;
}

export function validateWeatherRange(start, end, today = new Date()) {
  if (!start || !end) return "Choose both dates.";
  if (!/^\d{4}-\d{2}-\d{2}$/.test(start) || !/^\d{4}-\d{2}-\d{2}$/.test(end)) return "Dates must be YYYY-MM-DD.";
  if (start > end) return "Start date must be on or before the end date.";
  if (end > ymd(today)) return "End date cannot be in the future (use the forecast view).";
  const days = (new Date(end) - new Date(start)) / 86400000 + 1;
  if (days > 366) return "Range is limited to 366 days.";
  if (start < "1940-01-01") return "Start date is before the archive begins (1940-01-01).";
  return null;
}
