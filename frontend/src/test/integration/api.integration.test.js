// Integration test: the REAL src/services/api.js against a RUNNING backend (default http://127.0.0.1:8000).
//   npm run test:integration            (start the backend first)
// Suites are skipped automatically when the backend is not reachable. Writes data to the backend's database (creates test alerts/reports).
import { describe, expect, it } from "vitest";
import * as api from "../../services/api";

const JPEG_B64 = "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAYEBQYFBAYGBQYHBwYIChAKCgkJChQODwwQFxQYGBcUFhYaHSUfGhsjHBYWICwgIyYnKSopGR8tMC0oMCUoKSj/2wBDAQcHBwoIChMKChMoGhYaKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCj/wAARCABIAGADASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwD5zjh9qtRw+1WY4farMcPtX3E6pzYesVo4farUcPtVmOGrMcPtXLOqe3h6xWjh9qtRw+1WY4farUcPtXNOqe5h6xVjh9qtRw+1WY4farUcPtXNOqe3h6xWjh9qsxw1Zjh9qtRw+1c06p7mHrHOeLYf+Kcu+P7n/oa155HD7V6t4th/4py74/uf+hrXnkcNerltX9y/X9Efn/Gtb/hRp/4F/wClSNCOH2qzHD7VZjh9qtRw1M6p+dYesVo4farMcPtVmOH2q1HD7Vyzqnt4esVo4farMcPtVqOH2qzHD7VzTqnuYesVo4farUcPtVmOH2qzHD7VzTqnt4esVo4atRw+1WY4farMcPtXNOqe5h6xzvi2D/inLvj+5/6GteeRw16r4tg/4py74/uf+hrXnscPtXq5bV/cv1/RH5/xrW/4Uaf+Bf8ApUi/HD7Vajh9qsxw1Zjh9qidU/OsPXK0cPtVqOH2qzHD7Vajh9q5p1T28PXKscPtVqOH2qzHD7Vajh9q5p1T3MPXK0cPtVmOGrMcPtVqOH2rlnVPbw9crRw+1WY4farMcPtVqOH2rmnVPcw9c5zxbD/xTl3x/c/9DWvPI4favVvFsP8AxTl3x/c/9DWvPI4favWy2r+5fr+iPz/jWv8A8KNP/Av/AEqRoRw+1WY4farMcPtVqOH2qJ1T86w9crRw+1WY4farUcPtVmOH2rmnVPbw9crRw+1Wo4farMcPtVmOH2rmnVPcw9crRw1ajh9qsxw+1WY4fauWdU9vD1ytHD7Vajh9qsxw+1Wo4fauadU9zD1znPFsP/FOXf8AwD/0Na88jh9q9W8Ww/8AFOXf/AP/AENa88jh9q9bLav7l+v6I/P+Na//AAo0/wDAv/SpF+OH2q1HD7UUUTkz8+w82WY4farUcPtRRXNOTPbw82Wo4farMcNFFcs5M9zDzZajh9qsxw+1FFc05M9vDzZajh9qsxw+1FFc05M9vDzZn+LYf+Kcu/8AgH/oa155HD7UUV62WyfsX6/oj8/41m/7Rp/4F/6VI//Z";
const base = api.API_BASE;
const up = await fetch(base + "/api/health").then((r) => r.ok).catch(() => false);
const jpeg = () => new File([Buffer.from(JPEG_B64, "base64")], "test.jpg", { type: "image/jpeg" });
const FEATS = { crack_count: 3, loose_rock_count: 5, rockfall_count: 6, avg_confidence: 0.8, elevation_m: 84, slope_deg: 19, rainfall_24h_mm: 80, temperature_c: 30, relative_humidity_pct: 95, wind_speed_kmh: 30 };

describe.skipIf(!up)(`integration against ${base}`, () => {
  it("health reports components", async () => { const h = await api.getHealth(); expect(h.status).toBe("ok"); expect(h.components.database.configured).toBe(true); expect(h.components.risk_model.experimental).toBe(true); });
  it("CORS allows the Vite dev origin (browser preflight for GET and PATCH)", async () => {
    for (const method of ["GET", "PATCH", "POST"]) {
      const r = await fetch(base + "/api/zones", { method: "OPTIONS", headers: { Origin: "http://localhost:5173", "Access-Control-Request-Method": method, "Access-Control-Request-Headers": "content-type" } });
      expect(r.status).toBe(200); expect(r.headers.get("access-control-allow-origin")).toBe("http://localhost:5173"); expect(r.headers.get("access-control-allow-methods")).toContain(method);
    }
    const g = await fetch(base + "/api/zones", { headers: { Origin: "http://localhost:5173" } }); expect(g.headers.get("access-control-allow-origin")).toBe("http://localhost:5173");
  });
  it("zones: 10 illustrative zones with polygon geometry", async () => { const z = await api.getZones(); expect(z.count).toBe(10); expect(z.items.every((x) => x.is_illustrative && x.geometry.type === "Polygon" && Number.isFinite(x.centroid_lat))).toBe(true); const one = await api.getZone("Z05"); expect(one.terrain.slope_mean_deg).toBeGreaterThan(0); });
  it("terrain endpoints and map image", async () => {
    const info = await api.getTerrainInfo(); expect(info.validation.crs).toBe("EPSG:4326"); expect((await api.getTerrainZones()).count).toBe(10); const s = await api.getSlope({ zone_id: "Z05" }); expect(s.slope_deg).toBeGreaterThanOrEqual(0);
    const r = await fetch(api.terrainMapUrl("slope")); expect(r.headers.get("content-type")).toBe("image/png");
    await expect(api.getSlope({ lat: 10, lon: 79.4 })).rejects.toMatchObject({ normalized: { status: 422 } });
  });
  it("weather: either real data with attribution, or a clean 'unavailable' error (never fake values)", async () => {
    try { const w = await api.getWeather("current", { zone_id: "Z05" }); expect(w.attribution).toMatch(/Open-Meteo/); expect(w.observations.length).toBe(1); expect(w.data_type).toBe("current"); }
    catch (e) { expect(e.normalized.status).toBe(503); expect(e.normalized.kind).toBe("unavailable"); }
    const st = await api.getWeatherStatus(false); expect(["ok", "degraded", "unavailable", "unknown"]).toContain(st.service_status);
    await expect(api.getWeather("historical", { zone_id: "Z05", start_date: "2026-10-10", end_date: "2026-10-01" })).rejects.toMatchObject({ normalized: { status: 400 } });
    await expect(api.getWeather("current", { zone_id: "Z99" })).rejects.toMatchObject({ normalized: { status: 404 } });
  });
  it("image upload -> detection -> (pipeline) risk; failures are explicit, never invented", async () => {
    const zone = "Z04"; const bad = new File(["not an image"], "x.jpg", { type: "image/jpeg" }); await expect(api.uploadImage(bad, zone)).rejects.toMatchObject({ normalized: { status: 400 } });
    const up1 = await api.uploadImage(jpeg(), zone); expect(up1.image_id).toBeGreaterThan(0); expect(up1.zone_id).toBe(zone);
    let det = null; try { det = await api.predictDetection(up1.image_id, null); } catch (e) { expect(e.normalized.kind).toBe("model_unavailable"); }
    if (det) {
      expect(det.counts).toHaveProperty("rockfall"); expect(det.conf_threshold).toBe(0.25); expect(det.detections.every((d) => d.confidence >= 0.25)).toBe(true);
      const ann = await fetch(api.assetUrl(det.annotated_url)); expect(ann.headers.get("content-type")).toBe("image/jpeg");
      const low = await api.predictDetection(up1.image_id, 0.05); expect(low.conf_threshold).toBe(0.05); expect(low.counts_at_feature_threshold).toBeDefined();
      try { const r = await api.predictRisk({ zone_id: zone, mode: "pipeline", detection_id: det.detection_id }); expect(r.input_source).toBe("pipeline"); expect(Object.keys(r.features_used).length).toBe(10); expect(r.model_status).toMatch(/EXPERIMENTAL/); }
      catch (e) { expect(["unavailable", "insufficient_inputs"]).toContain(e.normalized.kind); }
    }
    const h = await api.getDetectionHistory({ limit: 5 }); expect(h).toHaveProperty("items");
  });
  it("risk what-if -> alert -> acknowledge -> resolve (full alert lifecycle through the API service)", async () => {
    const r = await api.predictRisk({ zone_id: "Z06", mode: "manual", features: FEATS }); expect(r.risk_class).toBe("High"); expect(r.alert.status).toBe("open"); expect(r.labels_are_synthetic).toBe(true);
    const a = await api.getAlert(r.alert.alert_id); expect(a.evidence.features.slope_deg).toBe(19); expect(a.disclaimer).toMatch(/Not a certified/);
    const ack = await api.updateAlert(a.alert_id, "acknowledged", "integration test"); expect(ack.status).toBe("acknowledged"); expect(ack.note).toBe("integration test");
    const res = await api.updateAlert(a.alert_id, "resolved", null); expect(res.status).toBe("resolved");
    await expect(api.updateAlert(a.alert_id, "acknowledged", null)).rejects.toMatchObject({ normalized: { status: 409 } });
    const list = await api.getAlerts({ status: "resolved", zone_id: "Z06", limit: 5 }); expect(list.items.some((x) => x.alert_id === a.alert_id)).toBe(true);
    await expect(api.predictRisk({ zone_id: "Z06", mode: "manual", features: { ...FEATS, relative_humidity_pct: 150 } })).rejects.toMatchObject({ normalized: { status: 422 } });
    const m = await api.getRiskModel(); expect(m.evaluation_WARNING).toMatch(/NOT real-world/); expect((await api.getRiskHistory({ zone_id: "Z06" })).count).toBeGreaterThan(0);
  });
  it("system consistency check passes on live data (no failed checks)", async () => { const c = await api.getConsistency(); expect(c.failed).toBe(0); expect(c.checks.map((x) => x.name)).toContain("risk_predictions_consistent"); expect(c.passed).toBeGreaterThanOrEqual(10); });
  it("dashboard reflects the data", async () => { const d = await api.getDashboard(); expect(d.total_zones).toBe(10); expect(d.model_notice).toMatch(/EXPERIMENTAL/); expect(d.risk_distribution).toHaveProperty("High"); });
  it("reports: generate every type, list, fetch, and download csv/json/md", async () => {
    for (const t of ["detection", "zone_risk", "weather_summary", "alert_history", "model_evaluation"]) {
      const r = await api.generateReport({ report_type: t }); expect(r.report_type).toBe(t); expect(r.content.notes[0]).toMatch(/EXPERIMENTAL/);
      for (const f of ["csv", "json", "md"]) { const d = await fetch(`${base}/api/reports/${r.report_id}/download?format=${f}`); expect(d.status).toBe(200); expect(d.headers.get("content-disposition")).toContain(r.report_code); }
    }
    expect((await api.getReports({ limit: 10 })).count).toBeGreaterThan(0); await expect(api.generateReport({ report_type: "detection", zone_id: "Z99" })).rejects.toMatchObject({ normalized: { status: 404 } });
  });
  it("network failure gives the friendly normalised error", async () => { const { default: axios } = await import("axios"); try { await axios.get("http://127.0.0.1:9/api/health", { timeout: 2000 }); } catch (e) { expect(api.apiError(e).kind).toBe("network"); } });
});
