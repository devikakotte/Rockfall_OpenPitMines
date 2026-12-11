import { describe, expect, it, vi } from "vitest";
import { API_BASE, apiError, assetUrl, downloadReport, http, terrainMapUrl } from "../services/api";
import { FEATURES, fmtNum, fmtTime, validateFeatureForm, validateImageFile, validateWeatherRange, ymd } from "../utils/format";

const ok = Object.fromEntries(FEATURES.map((f) => [f.key, "1"])); ok.crack_count = "0"; ok.loose_rock_count = "0"; ok.rockfall_count = "1"; ok.avg_confidence = "0.5";

describe("apiError normalisation", () => {
  it("network failure", () => { const e = apiError({ message: "Network Error" }); expect(e.kind).toBe("network"); expect(e.message).toMatch(/Cannot reach the backend/); });
  it("timeout", () => expect(apiError({ code: "ECONNABORTED" }).kind).toBe("timeout"));
  it("503 detail object keeps kind + message", () => {
    const e = apiError({ response: { status: 503, data: { detail: { status: "model_unavailable", detail: "weights missing" } } } }); expect(e).toMatchObject({ status: 503, kind: "model_unavailable", message: "weights missing" });
  });
  it("409 insufficient inputs", () => expect(apiError({ response: { status: 409, data: { detail: { status: "insufficient_inputs", detail: "no image analysis" } } } }).kind).toBe("insufficient_inputs"));
  it("422 validation array becomes problems", () => {
    const e = apiError({ response: { status: 422, data: { detail: [{ loc: ["body", "features", "slope_deg"], msg: "bad" }] } } }); expect(e.kind).toBe("validation"); expect(e.problems[0]).toBe("features.slope_deg: bad");
  });
  it("risk 422 problems list passes through", () => expect(apiError({ response: { status: 422, data: { detail: { status: "invalid_features", problems: ["missing: rainfall_24h_mm"] } } } }).problems).toEqual(["missing: rainfall_24h_mm"]));
  it("plain string detail", () => expect(apiError({ response: { status: 404, data: { detail: "zone not found" } } }).message).toBe("zone not found"));
});
describe("url helpers", () => {
  it("builds absolute urls", () => { expect(assetUrl("/api/x")).toBe(`${API_BASE}/api/x`); expect(assetUrl(null)).toBeNull(); expect(assetUrl("http://a/b")).toBe("http://a/b"); expect(terrainMapUrl("slope")).toBe(`${API_BASE}/api/terrain/maps/slope`); });
});
describe("downloadReport", () => {
  it("creates a file named from Content-Disposition", async () => {
    const click = vi.fn(); const orig = document.createElement.bind(document);
    vi.spyOn(document, "createElement").mockImplementation((t) => { const el = orig(t); if (t === "a") el.click = click; return el; });
    vi.spyOn(http, "get").mockResolvedValue({ data: new Blob(["x"]), headers: { "content-disposition": 'attachment; filename="RPT-1.csv"' } });
    expect(await downloadReport(1, "csv")).toBe("RPT-1.csv"); expect(click).toHaveBeenCalled(); vi.restoreAllMocks();
  });
  it("rejects with a normalised error", async () => {
    vi.spyOn(http, "get").mockRejectedValue({ response: { status: 404, data: { detail: "report 9 not found" } } });
    await expect(downloadReport(9, "csv")).rejects.toMatchObject({ normalized: { status: 404 } }); vi.restoreAllMocks();
  });
});
describe("validation helpers", () => {
  it("feature form accepts valid values", () => expect(validateFeatureForm(ok).ok).toBe(true));
  it("rejects missing, non-numeric, range and integer errors", () => {
    const r = validateFeatureForm({ ...ok, relative_humidity_pct: "150", slope_deg: "abc", rainfall_24h_mm: "", crack_count: "1.5" });
    expect(r.errors).toMatchObject({ relative_humidity_pct: expect.stringMatching(/between/), slope_deg: "Must be a number", rainfall_24h_mm: "Required", crack_count: "Must be a whole number" });
  });
  it("confidence consistency rule", () => {
    expect(validateFeatureForm({ ...ok, rockfall_count: "0", avg_confidence: "0.5" }).errors.avg_confidence).toMatch(/must be 0/i);
    expect(validateFeatureForm({ ...ok, avg_confidence: "0" }).errors.avg_confidence).toMatch(/above 0/i);
    expect(validateFeatureForm({ ...ok, rockfall_count: "0", avg_confidence: "0" }).ok).toBe(true);
  });
  it("image file rules", () => {
    expect(validateImageFile(null)).toMatch(/Choose/); expect(validateImageFile(new File(["x"], "a.txt", { type: "text/plain" }))).toMatch(/JPEG or PNG/);
    expect(validateImageFile(new File([new Uint8Array(11 * 1024 * 1024)], "a.jpg", { type: "image/jpeg" }))).toMatch(/larger than/); expect(validateImageFile(new File(["x"], "a.jpg", { type: "image/jpeg" }))).toBeNull(); expect(validateImageFile(new File([], "a.jpg", { type: "image/jpeg" }))).toMatch(/empty/);
  });
  it("weather range rules", () => {
    const today = new Date(2026, 9, 31); expect(validateWeatherRange("2026-10-10", "2026-10-01", today)).toMatch(/before/); expect(validateWeatherRange("2026-10-01", "2026-11-05", today)).toMatch(/future/);
    expect(validateWeatherRange("2025-01-01", "2026-10-01", today)).toMatch(/366/); expect(validateWeatherRange("", "2026-10-01", today)).toMatch(/both/); expect(validateWeatherRange("2026-10-01", "2026-10-20", today)).toBeNull();
  });
  it("fmtTime is unambiguous (month name) and handles bad input", () => { expect(fmtTime("2026-11-15T12:00:00Z")).toMatch(/Nov/); expect(fmtTime(null)).toBe("—"); expect(fmtTime("garbage")).toBe("—"); });
  it("formatting", () => { expect(fmtNum(null)).toBe("—"); expect(fmtNum(3.14159, 2)).toBe("3.14"); expect(ymd(new Date(2026, 0, 5))).toBe("2026-01-05"); });
});
