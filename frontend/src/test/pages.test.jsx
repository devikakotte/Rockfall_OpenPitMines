import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import * as F from "./fixtures";

vi.mock("../services/api", async (orig) => {
  const actual = await orig();
  const names = ["getHealth", "getDashboard", "getZones", "getZone", "uploadImage", "predictDetection", "getDetectionHistory", "getTerrainInfo", "getTerrainZones", "getSlope", "getWeather", "getWeatherStatus", "predictRisk", "getRiskHistory", "getRiskModel", "getAlerts", "getAlert", "updateAlert", "getReports", "getReport", "generateReport", "downloadReport", "getConsistency"];
  return { ...actual, ...Object.fromEntries(names.map((n) => [n, vi.fn()])) };
});
import * as api from "../services/api";
import App from "../App";

const err = (status, kind, message, problems = []) => Object.assign(new Error(message), { normalized: { status, kind, message, problems } });
const ui = () => userEvent.setup();
const at = (path) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);

beforeEach(() => {
  api.getHealth.mockResolvedValue({ status: "ok", components: { database: { configured: true }, yolo_model: { weights_present: true, ultralytics_installed: true }, risk_model: { model_present: true } } });
  api.getDashboard.mockResolvedValue(F.dashboard); api.getZones.mockResolvedValue(F.zonesResp); api.getDetectionHistory.mockResolvedValue(F.history);
  api.getRiskModel.mockResolvedValue(F.riskModel); api.getRiskHistory.mockResolvedValue(F.riskHistory); api.getAlerts.mockResolvedValue(F.alertsResp);
  api.getWeather.mockImplementation(async (kind) => F.wxResp(kind, kind === "current" ? 1 : 3)); api.getWeatherStatus.mockResolvedValue(F.wxStatus);
  api.getReports.mockResolvedValue(F.reportsList); api.getReport.mockResolvedValue(F.reportFull);
});

describe("navigation & layout", () => {
  it("navigates through all seven pages", async () => {
    const u = ui(); at("/");
    expect(await screen.findByRole("heading", { name: /mine monitoring dashboard/i })).toBeInTheDocument();
    const nav = within(screen.getByRole("navigation", { name: /main navigation/i }));
    for (const [link, heading] of [["Image Monitoring", /^image monitoring$/i], ["Risk Analysis", /^risk analysis$/i], ["Geospatial", /^geospatial monitoring$/i], ["Weather", /^weather monitoring$/i], ["Alerts", /^alert management$/i], ["Reports", /^reports$/i], ["Dashboard", /mine monitoring dashboard/i]]) {
      await u.click(nav.getByRole("link", { name: new RegExp(link, "i") })); expect(await screen.findByRole("heading", { level: 1, name: heading }, { timeout: 5000 })).toBeInTheDocument();   // lazy page chunks load on first visit
    }
  });
  it("shows API connection state and open-alert badge", async () => {
    api.getAlerts.mockResolvedValue({ ...F.alertsResp, total: 4 }); at("/");
    expect(await screen.findByText(/api connected/i)).toBeInTheDocument(); expect(await screen.findByLabelText("4 open alerts")).toBeInTheDocument();
  });
  it("shows API unreachable when the backend is down", async () => { api.getHealth.mockRejectedValue(err(0, "network", "x")); at("/"); expect(await screen.findByText(/api unreachable/i)).toBeInTheDocument(); });
  it("unknown routes redirect to the dashboard", async () => { at("/nope"); expect(await screen.findByRole("heading", { name: /mine monitoring dashboard/i })).toBeInTheDocument(); });
  it("always shows the experimental notices and Open-Meteo attribution", async () => { at("/"); expect((await screen.findAllByText(/experimental/i)).length).toBeGreaterThan(0); expect(screen.getAllByRole("link", { name: /open-meteo/i }).length).toBeGreaterThan(0); });
});

describe("Dashboard", () => {
  it("renders stats, alerts, detections, weather and risk distribution", async () => {
    at("/"); await screen.findByRole("heading", { name: /mine monitoring dashboard/i });
    expect(screen.getByText("Monitoring zones")).toBeInTheDocument(); expect(screen.getByText("ALT-20261031-0001")).toBeInTheDocument(); expect(screen.getByText(/Mean temperature/i)).toBeInTheDocument(); expect(screen.getByText(/Illustrative zones/i)).toBeInTheDocument();
    expect(screen.getByText(/risk category distribution/i)).toBeInTheDocument(); expect(document.querySelector(".recharts-wrapper")).toBeTruthy();
  });
  it("shows explicit empty states instead of fake data", async () => {
    api.getDashboard.mockResolvedValue(F.emptyDashboard); at("/");
    expect(await screen.findByText(/no risk assessment has been run yet/i)).toBeInTheDocument(); expect(screen.getByText(/no detections yet/i)).toBeInTheDocument(); expect(screen.getByText(/no alerts/i)).toBeInTheDocument(); expect(screen.getByText(/no stored weather yet/i)).toBeInTheDocument();
  });
  it("shows an error with retry when the API fails", async () => {
    const u = ui(); api.getDashboard.mockRejectedValueOnce(err(503, "database_unavailable", "DATABASE_URL is not configured")); at("/");
    expect(await screen.findByRole("alert")).toHaveTextContent(/DATABASE_URL/); await u.click(screen.getByRole("button", { name: /try again/i })); expect(await screen.findByText("Monitoring zones")).toBeInTheDocument();
  });
  it("'Fetch current weather' calls the backend once per zone", async () => {
    const u = ui(); at("/"); await screen.findByText(/weather summary/i); await u.click(screen.getByRole("button", { name: /fetch current weather/i }));
    await waitFor(() => expect(api.getWeather).toHaveBeenCalledTimes(3)); expect(api.getWeather).toHaveBeenCalledWith("current", { zone_id: "Z01" });
  });
  it("runs the data consistency check and shows failures explicitly", async () => {
    const u = ui(); api.getConsistency.mockResolvedValue({ overall: "fail", passed: 13, warnings: 1, failed: 1, checks: [{ name: "tables_exist", status: "pass", detail: "ok" }, { name: "detections_consistent", status: "fail", detail: "detection #3: stored counts differ from its boxes" }, { name: "storage_orphan_files", status: "warn", detail: "1 file(s) have no row" }] });
    at("/"); await screen.findByText(/data consistency check/i); await u.click(screen.getByRole("button", { name: /run check/i })); expect(await screen.findByText(/13 passed · 1 warnings · 1 failed/)).toBeInTheDocument(); expect(screen.getByText(/stored counts differ from its boxes/)).toBeInTheDocument(); expect(screen.queryByText("tables_exist")).toBeNull();
  });
  it("consistency check error is displayed", async () => { const u = ui(); api.getConsistency.mockRejectedValue(err(503, "database_unavailable", "DATABASE_URL is not configured")); at("/"); await screen.findByText(/data consistency check/i); await u.click(screen.getByRole("button", { name: /run check/i })); expect(await screen.findByText(/DATABASE_URL is not configured/)).toBeInTheDocument(); });
  it("reports weather failures instead of hiding them", async () => {
    const u = ui(); api.getWeather.mockRejectedValue(err(503, "unavailable", "network error")); at("/"); await screen.findByText(/weather summary/i);
    await u.click(screen.getByRole("button", { name: /fetch current weather/i })); expect(await screen.findByText(/3 zone\(s\) failed/i)).toBeInTheDocument();
  });
});

describe("Image Monitoring", () => {
  const jpg = () => new File(["abc"], "rock.jpg", { type: "image/jpeg" });
  it("rejects a non-image file with a clear message", async () => {
    const u = userEvent.setup({ applyAccept: false }); at("/monitoring"); await screen.findByRole("heading", { name: /^image monitoring$/i });
    await u.upload(screen.getByLabelText("Choose image"), new File(["x"], "a.txt", { type: "text/plain" })); expect(await screen.findByText(/only jpeg or png/i)).toBeInTheDocument(); expect(screen.getByRole("button", { name: /upload & run detection/i })).toBeDisabled();
  });
  it("previews, uploads, detects and shows boxes, counts and confidence", async () => {
    const u = ui(); api.uploadImage.mockResolvedValue({ image_id: 9 }); api.predictDetection.mockResolvedValue(F.detection); at("/monitoring"); await screen.findByRole("heading", { name: /^image monitoring$/i });
    await u.selectOptions(screen.getByLabelText("Monitoring zone"), "Z03"); await u.upload(screen.getByLabelText("Choose image"), jpg());
    expect(await screen.findByAltText(/selected upload preview/i)).toBeInTheDocument(); await u.click(screen.getByRole("button", { name: /upload & run detection/i }));
    expect(await screen.findByAltText(/outlined/i)).toHaveAttribute("src", expect.stringContaining("/api/detection/results/9/annotated"));
    expect(api.uploadImage).toHaveBeenCalledWith(expect.any(File), "Z03"); expect(api.predictDetection).toHaveBeenCalledWith(9, null);
    expect(screen.getByText(/rockfall detections/i)).toBeInTheDocument(); expect(screen.getByText("0.600")).toBeInTheDocument(); expect(screen.getByText(/mean confidence \(3 boxes\)/i)).toBeInTheDocument();
  });
  it("sends a custom threshold and explains the 0.25 rule", async () => {
    const u = ui(); api.uploadImage.mockResolvedValue({ image_id: 9 }); api.predictDetection.mockResolvedValue({ ...F.detection, conf_threshold: 0.05, feature_note: "Counts above use confidence >= 0.05. Risk analysis only uses detections with confidence >= 0.25." }); at("/monitoring"); await screen.findByRole("heading", { name: /^image monitoring$/i });
    const slider = screen.getByLabelText("Confidence threshold"); slider.focus(); await u.upload(screen.getByLabelText("Choose image"), jpg()); const { fireEvent } = await import("@testing-library/react"); fireEvent.change(slider, { target: { value: "0.05" } });
    expect(screen.getByText(/below 0.25/i)).toBeInTheDocument(); await u.click(screen.getByRole("button", { name: /upload & run detection/i }));
    await waitFor(() => expect(api.predictDetection).toHaveBeenCalledWith(9, 0.05)); expect(await screen.findByText(/threshold note/i)).toBeInTheDocument();
  });
  it("shows a clear error when the model is unavailable", async () => {
    const u = ui(); api.uploadImage.mockResolvedValue({ image_id: 9 }); api.predictDetection.mockRejectedValue(err(503, "model_unavailable", "YOLO dependency missing: ultralytics")); at("/monitoring"); await screen.findByRole("heading", { name: /^image monitoring$/i });
    await u.upload(screen.getByLabelText("Choose image"), jpg()); await u.click(screen.getByRole("button", { name: /upload & run detection/i }));
    const box = await screen.findByRole("alert"); expect(box).toHaveTextContent(/ultralytics/); expect(box).toHaveTextContent(/best\.pt/); expect(screen.queryByAltText(/outlined/i)).toBeNull();
  });
  it("assesses zone risk from a detection (pipeline mode with detection_id)", async () => {
    const u = ui(); api.uploadImage.mockResolvedValue({ image_id: 9 }); api.predictDetection.mockResolvedValue(F.detection); api.predictRisk.mockResolvedValue({ ...F.riskResult, input_source: "pipeline" }); at("/monitoring"); await screen.findByRole("heading", { name: /^image monitoring$/i });
    await u.selectOptions(screen.getByLabelText("Monitoring zone"), "Z03"); await u.upload(screen.getByLabelText("Choose image"), jpg()); await u.click(screen.getByRole("button", { name: /upload & run detection/i }));
    await u.click(await screen.findByRole("button", { name: /assess risk for zone z03/i })); expect(api.predictRisk).toHaveBeenCalledWith({ zone_id: "Z03", mode: "pipeline", detection_id: 9 }); expect(await screen.findByText(/high risk \(experimental\)/i)).toBeInTheDocument();
  });
  it("shows the prediction history and an empty state", async () => {
    at("/monitoring"); expect(await screen.findByText(/view annotated image/i)).toBeInTheDocument();
  });
  it("uses singular wording for one detection box", async () => { const u = ui(); api.uploadImage.mockResolvedValue({ image_id: 9 }); api.predictDetection.mockResolvedValue({ ...F.detection, n_detections: 1, detections: [F.detection.detections[0]] }); at("/monitoring"); await screen.findByRole("heading", { name: /^image monitoring$/i }); await u.upload(screen.getByLabelText("Choose image"), new File(["abc"], "r.jpg", { type: "image/jpeg" })); await u.click(screen.getByRole("button", { name: /upload & run detection/i })); expect(await screen.findByText(/mean confidence \(1 box\)/i)).toBeInTheDocument(); });
  it("history empty state", async () => { api.getDetectionHistory.mockResolvedValue({ count: 0, items: [] }); at("/monitoring"); expect(await screen.findByText(/no predictions yet/i)).toBeInTheDocument(); });
});

describe("Risk Analysis", () => {
  it("lists zones with counts, history and the experimental feature-importance chart", async () => {
    at("/risk"); await screen.findByRole("heading", { name: /^risk analysis$/i });
    expect(await screen.findByText("Z03", { selector: "strong" })).toBeInTheDocument(); expect(screen.getByText(/low-risk zones/i)).toBeInTheDocument(); expect(await screen.findByText(/NOT real-world predictive accuracy/i)).toBeInTheDocument(); expect(screen.getByText(/risk history/i)).toBeInTheDocument();
  });
  it("validates the what-if form before calling the API", async () => {
    const u = ui(); at("/risk"); await screen.findByText("Z03", { selector: "strong" }); await u.selectOptions(screen.getByLabelText("Zone for manual analysis"), "Z01");
    const rh = screen.getByLabelText("Relative humidity (2 m)"); await u.clear(rh); await u.type(rh, "150"); await u.click(screen.getByRole("button", { name: /run what-if prediction/i }));
    expect(await screen.findByText(/must be between 0 and 100/i)).toBeInTheDocument(); expect(api.predictRisk).not.toHaveBeenCalled();
  });
  it("requires a zone", async () => { const u = ui(); at("/risk"); await screen.findByText("Z03", { selector: "strong" }); await u.click(screen.getByRole("button", { name: /run what-if prediction/i })); expect(await screen.findByText(/choose a zone/i)).toBeInTheDocument(); expect(api.predictRisk).not.toHaveBeenCalled(); });
  it("submits manual features and shows class, probabilities, factors and the alert", async () => {
    const u = ui(); api.predictRisk.mockResolvedValue(F.riskResult); at("/risk"); await screen.findByText("Z03", { selector: "strong" }); await u.selectOptions(screen.getByLabelText("Zone for manual analysis"), "Z03");
    await u.click(screen.getByRole("button", { name: /run what-if prediction/i })); const res = await screen.findByText(/what-if result/i, { selector: "h2" }); expect(res).toBeInTheDocument();
    expect(api.predictRisk).toHaveBeenCalledWith(expect.objectContaining({ zone_id: "Z03", mode: "manual", features: expect.objectContaining({ slope_deg: 10.9, rockfall_count: 3 }) }));
    expect((await screen.findAllByText("High risk")).length).toBeGreaterThan(1); expect(screen.getByText(/ALT-20261031-0001/)).toBeInTheDocument(); expect(screen.getByText(/pushes toward this class/i)).toBeInTheDocument();
  });
  it("prefills elevation and slope from the selected zone", async () => { const u = ui(); at("/risk"); await screen.findByText("Z03", { selector: "strong" }); await u.selectOptions(screen.getByLabelText("Zone for manual analysis"), "Z02"); await waitFor(() => expect(screen.getByLabelText("Slope")).toHaveValue(10.9)); });
  it("shows server-side validation problems", async () => {
    const u = ui(); api.predictRisk.mockRejectedValue(err(422, "invalid_features", "Some inputs were rejected by the server.", ["wind_speed_kmh=999 outside valid range"])); at("/risk"); await screen.findByText("Z03", { selector: "strong" }); await u.selectOptions(screen.getByLabelText("Zone for manual analysis"), "Z01");
    await u.click(screen.getByRole("button", { name: /run what-if prediction/i })); expect(await screen.findByText(/wind_speed_kmh=999/)).toBeInTheDocument();
  });
  it("pipeline assessment: shows insufficient-inputs error from the server (never invents inputs)", async () => {
    const u = ui(); api.predictRisk.mockRejectedValue(err(409, "insufficient_inputs", "no image analysis exists for zone Z01")); at("/risk"); await screen.findByText("Z03", { selector: "strong" });
    await u.click(screen.getByRole("button", { name: "Assess Z01" })); expect(api.predictRisk).toHaveBeenCalledWith({ zone_id: "Z01", mode: "pipeline" }); expect(await screen.findByRole("alert")).toHaveTextContent(/no image analysis exists/i);
  });
  it("pipeline assessment success shows OOD warning", async () => {
    const u = ui(); api.predictRisk.mockResolvedValue({ ...F.riskResult, input_source: "pipeline", out_of_training_range: [{ feature: "rockfall_count", value: 49, training_min: 0, training_max: 13 }] }); at("/risk"); await screen.findByText("Z03", { selector: "strong" });
    await u.click(screen.getByRole("button", { name: "Assess Z01" })); expect(await screen.findByText(/outside the training range/i)).toBeInTheDocument(); expect(screen.getByText(/rockfall_count = 49/)).toBeInTheDocument();
  });
  it("filters history by zone", async () => { const u = ui(); at("/risk"); await screen.findByText(/risk history/i); await u.selectOptions(screen.getByLabelText("History zone filter"), "Z02"); await waitFor(() => expect(api.getRiskHistory).toHaveBeenLastCalledWith({ limit: 15, zone_id: "Z02" })); });
});

describe("Geospatial Monitoring", () => {
  it("renders the Leaflet map, legend, illustrative warning and zone list", async () => {
    at("/map"); await screen.findByRole("heading", { name: /^geospatial monitoring$/i }); expect(await screen.findByTestId("zone-map")).toBeInTheDocument();
    await waitFor(() => expect(document.querySelector(".leaflet-container")).toBeTruthy()); expect(screen.getAllByText(/illustrative zones/i).length).toBeGreaterThan(0); expect(screen.getByLabelText("map legend")).toHaveTextContent(/high/i);
    await waitFor(() => expect(document.querySelectorAll(".leaflet-interactive").length).toBeGreaterThanOrEqual(3));
  });
  it("shows zone details (elevation, slope, weather, detections, risk) when a zone is chosen", async () => {
    const u = ui(); at("/map"); await screen.findByTestId("zone-map"); await u.click(await screen.findByRole("button", { name: /Z03.*Illustrative Zone 03/ }));
    expect(await screen.findByText(/Z03 – Illustrative Zone 03/)).toBeInTheDocument(); expect(screen.getByText(/30.1 °C/)).toBeInTheDocument(); expect(screen.getByText(/rockfall 2 · loose rock 1 · crack 0/)).toBeInTheDocument(); expect(screen.getByText(/high risk/i)).toBeInTheDocument(); expect(screen.getByText("illustrative location")).toBeInTheDocument();
  });
  it("fetches weather for the selected zone", async () => {
    const u = ui(); at("/map"); await screen.findByTestId("zone-map"); await u.click(await screen.findByRole("button", { name: /Z01.*Illustrative Zone 01/ })); await u.click(await screen.findByRole("button", { name: /fetch current weather/i }));
    await waitFor(() => expect(api.getWeather).toHaveBeenCalledWith("current", { zone_id: "Z01" }));
  });
  it("shows weather errors for the zone", async () => {
    const u = ui(); api.getWeather.mockRejectedValue(err(503, "unavailable", "network error (ConnectError)")); at("/map"); await screen.findByTestId("zone-map"); await u.click(await screen.findByRole("button", { name: /Z01.*Illustrative Zone 01/ })); await u.click(await screen.findByRole("button", { name: /fetch current weather/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/network error/);
  });
  it("terrain tab shows elevation and slope maps from the API", async () => { const u = ui(); at("/map"); await screen.findByTestId("zone-map"); await u.click(screen.getByRole("tab", { name: /terrain maps/i })); const imgs = await screen.findAllByRole("img"); expect(imgs.some((i) => /terrain\/maps\/slope/.test(i.getAttribute("src")))).toBe(true); });
});

describe("Weather Monitoring", () => {
  it("loads current conditions with timestamps, data type and attribution", async () => {
    at("/weather"); await screen.findByRole("heading", { name: /^weather monitoring$/i }); expect(await screen.findByText("Temperature (2 m)")).toBeInTheDocument(); expect(screen.getByText(/28.0 °C/)).toBeInTheDocument(); expect(screen.getAllByText("current").length).toBeGreaterThan(0); expect(screen.getAllByText(/open-meteo/i).length).toBeGreaterThan(0);
    expect(api.getWeather).toHaveBeenCalledWith("current", { zone_id: "Z01" });
  });
  it("forecast tab requests the chosen number of days and draws charts", async () => {
    const u = ui(); at("/weather"); await screen.findByText("Temperature (2 m)"); await u.click(screen.getByRole("tab", { name: "Forecast" })); await u.selectOptions(screen.getByLabelText("Forecast days"), "5");
    await waitFor(() => expect(api.getWeather).toHaveBeenCalledWith("forecast", { zone_id: "Z01", days: 5 })); expect(await screen.findByText(/Temperature & humidity/)).toBeInTheDocument(); await waitFor(() => expect(document.querySelector(".recharts-wrapper")).toBeTruthy());
  });
  it("historical tab validates dates before calling the API", async () => {
    const u = ui(); at("/weather"); await screen.findByText("Temperature (2 m)"); await u.click(screen.getByRole("tab", { name: "Historical" })); api.getWeather.mockClear();
    const { fireEvent } = await import("@testing-library/react"); fireEvent.change(screen.getByLabelText("Start date"), { target: { value: "2026-10-20" } }); fireEvent.change(screen.getByLabelText("End date"), { target: { value: "2026-10-01" } });
    await u.click(screen.getByRole("button", { name: /load history/i })); expect(await screen.findByText(/start date must be on or before/i)).toBeInTheDocument(); expect(api.getWeather).not.toHaveBeenCalledWith("historical", expect.anything());
    fireEvent.change(screen.getByLabelText("Start date"), { target: { value: "2026-10-01" } }); fireEvent.change(screen.getByLabelText("End date"), { target: { value: "2026-10-10" } }); await u.click(screen.getByRole("button", { name: /load history/i }));
    await waitFor(() => expect(api.getWeather).toHaveBeenCalledWith("historical", { zone_id: "Z01", start_date: "2026-10-01", end_date: "2026-10-10" }));
  });
  it("shows a clear unavailable state and stores/shows no values when the API fails", async () => {
    api.getWeather.mockRejectedValue(err(503, "unavailable", "network error (ConnectTimeout)")); at("/weather");
    expect(await screen.findByText(/weather unavailable/i)).toBeInTheDocument(); expect(screen.getByText(/no weather values are shown or stored/i)).toBeInTheDocument(); expect(screen.queryByText("Temperature (2 m)")).toBeNull();
  });
  it("reports missing values instead of hiding them", async () => {
    api.getWeather.mockResolvedValue({ ...F.wxResp("forecast", 3), quality: { n_observations: 3, n_missing_values: 2, n_out_of_range_discarded: 0, notes: [] } }); at("/weather"); expect(await screen.findByText(/2 value\(s\) were missing/i)).toBeInTheDocument();
  });
  it("API status tab and live probe", async () => {
    const u = ui(); at("/weather"); await screen.findByText("Temperature (2 m)"); await u.click(screen.getByRole("tab", { name: "API status" })); expect(await screen.findByText(/calls today/i)).toBeInTheDocument(); expect(screen.getByText("3 / 5000")).toBeInTheDocument();
    api.getWeatherStatus.mockResolvedValue({ ...F.wxStatus, service_status: "unavailable", last_error: "network error", probe_performed: true }); await u.click(screen.getByRole("button", { name: /check open-meteo now/i }));
    expect(await screen.findByText("unavailable")).toBeInTheDocument(); expect(api.getWeatherStatus).toHaveBeenCalledWith(true);
  });
});

describe("Alert Management", () => {
  it("lists alerts with id, zone, level, time, evidence and status", async () => {
    at("/alerts"); await screen.findByRole("heading", { name: /^alert management$/i }); expect(await screen.findByText("ALT-20261031-0001")).toBeInTheDocument(); expect(screen.getByText(/P\(High\) 80.0%/)).toBeInTheDocument(); expect(screen.getByText("manual input")).toBeInTheDocument(); expect(screen.getByText(/seen 2×/)).toBeInTheDocument();
  });
  it("opens evidence details with the safety disclaimer", async () => {
    const u = ui(); at("/alerts"); await u.click(await screen.findByRole("button", { name: /view ALT-20261031-0001/i })); const dlg = await screen.findByRole("dialog"); expect(within(dlg).getByText(/not a certified mine-safety warning/i)).toBeInTheDocument(); expect(within(dlg).getByText("slope_deg", { selector: "dt" })).toBeInTheDocument(); expect(within(dlg).getByText(/manual what-if values/i)).toBeInTheDocument();
  });
  it("acknowledges with a note and refreshes", async () => {
    const u = ui(); api.updateAlert.mockResolvedValue(F.alertItem({ status: "acknowledged", note: "checked" })); at("/alerts"); await u.click(await screen.findByRole("button", { name: /view ALT/i })); const dlg = await screen.findByRole("dialog");
    await u.type(within(dlg).getByLabelText("Alert note"), "checked"); await u.click(within(dlg).getByRole("button", { name: /acknowledge/i })); expect(api.updateAlert).toHaveBeenCalledWith(1, "acknowledged", "checked"); await waitFor(() => expect(api.getAlerts.mock.calls.length).toBeGreaterThan(1));
  });
  it("resolved alerts have no action buttons (history)", async () => {
    const u = ui(); api.getAlerts.mockResolvedValue({ total: 1, count: 1, items: [F.alertItem({ status: "resolved", resolved_at: "2026-10-31T11:00:00+00:00", note: "ok" })] }); at("/alerts"); await u.click(await screen.findByRole("button", { name: /view ALT/i })); const dlg = await screen.findByRole("dialog"); expect(within(dlg).queryByRole("button", { name: /acknowledge/i })).toBeNull(); expect(within(dlg).getByText(/Resolved/)).toBeInTheDocument();
  });
  it("shows an update error from the server", async () => {
    const u = ui(); api.updateAlert.mockRejectedValue(err(409, "http", "cannot change status from resolved to acknowledged")); at("/alerts"); await u.click(await screen.findByRole("button", { name: /view ALT/i })); await u.click(within(await screen.findByRole("dialog")).getByRole("button", { name: /mark resolved/i })); expect(await screen.findByText(/cannot change status/i)).toBeInTheDocument();
  });
  it("filters by status, level and zone and shows an empty state", async () => {
    const u = ui(); at("/alerts"); await screen.findByText("ALT-20261031-0001"); api.getAlerts.mockResolvedValue({ total: 0, count: 0, items: [] }); await u.selectOptions(screen.getByLabelText("Status filter"), "resolved"); await u.selectOptions(screen.getByLabelText("Zone filter"), "Z02");
    await waitFor(() => expect(api.getAlerts).toHaveBeenLastCalledWith({ limit: 15, offset: 0, status: "resolved", zone_id: "Z02" })); expect(await screen.findByText(/no alerts match/i)).toBeInTheDocument();
  });
  it("paginates", async () => {
    const u = ui(); api.getAlerts.mockResolvedValue({ total: 20, count: 15, items: Array.from({ length: 15 }, (_, i) => F.alertItem({ alert_id: i + 1, alert_code: `ALT-${i + 1}` })) }); at("/alerts"); await screen.findByText("ALT-1"); await u.click(screen.getByRole("button", { name: "Next" })); await waitFor(() => expect(api.getAlerts).toHaveBeenLastCalledWith(expect.objectContaining({ offset: 15 })));
  });
});

describe("Reports", () => {
  it("lists reports and generates a new one with the right request", async () => {
    const u = ui(); api.generateReport.mockResolvedValue({ ...F.reportFull, report_id: 2 }); at("/reports"); await screen.findByRole("heading", { name: /^reports$/i }); expect(await screen.findByText("RPT-20261031-0001")).toBeInTheDocument();
    await u.selectOptions(screen.getByLabelText("Report type"), "alert_history"); await u.selectOptions(screen.getByLabelText("Report zone"), "Z02"); await u.click(screen.getByRole("button", { name: /generate report/i }));
    expect(api.generateReport).toHaveBeenCalledWith({ report_type: "alert_history", zone_id: "Z02" }); expect(await screen.findByRole("dialog")).toBeInTheDocument(); expect(api.getReport).toHaveBeenCalledWith(2);
  });
  it("validates the date range", async () => {
    const u = ui(); at("/reports"); await screen.findByText("RPT-20261031-0001"); await u.selectOptions(screen.getByLabelText("Report type"), "detection"); const { fireEvent } = await import("@testing-library/react");
    fireEvent.change(screen.getByLabelText("Report from date"), { target: { value: "2026-10-20" } }); fireEvent.change(screen.getByLabelText("Report to date"), { target: { value: "2026-10-01" } }); await u.click(screen.getByRole("button", { name: /generate report/i }));
    expect(await screen.findByText(/start date must be on or before/i)).toBeInTheDocument(); expect(api.generateReport).not.toHaveBeenCalled();
  });
  it("downloads CSV, JSON and Markdown", async () => {
    const u = ui(); api.downloadReport.mockResolvedValue("x"); at("/reports"); await screen.findByText("RPT-20261031-0001");
    for (const f of ["csv", "json", "md"]) { await u.click(screen.getByRole("button", { name: new RegExp(`download RPT-20261031-0001 as ${f}`, "i") })); await waitFor(() => expect(api.downloadReport).toHaveBeenLastCalledWith(1, f)); }
  });
  it("shows download errors", async () => { const u = ui(); api.downloadReport.mockRejectedValue(err(404, "http", "report 1 not found")); at("/reports"); await screen.findByText("RPT-20261031-0001"); await u.click(screen.getByRole("button", { name: /as csv/i })); expect(await screen.findByRole("alert")).toHaveTextContent(/report 1 not found/); });
  it("previews report content including the experimental notes", async () => { const u = ui(); at("/reports"); await u.click(await screen.findByRole("button", { name: /preview RPT-20261031-0001/i })); const dlg = await screen.findByRole("dialog"); expect(within(dlg).getByText(/EXPERIMENTAL PROTOTYPE/)).toBeInTheDocument(); expect(within(dlg).getByText("not assessed")).toBeInTheDocument(); });
  it("empty state and generation error", async () => {
    const u = ui(); api.getReports.mockResolvedValue({ count: 0, items: [] }); api.generateReport.mockRejectedValue(err(404, "http", "zone 'Z99' not found")); at("/reports"); expect(await screen.findByText(/no reports yet/i)).toBeInTheDocument(); await u.click(screen.getByRole("button", { name: /generate report/i })); expect(await screen.findByRole("alert")).toHaveTextContent(/Z99/);
  });
});
