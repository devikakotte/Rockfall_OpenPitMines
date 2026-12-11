# Frontend (Stage 7) - React + Vite
Dark charcoal industrial dashboard. React 18, Vite, React Router 7, Axios, Leaflet 1.9, Recharts 2, lucide-react icons. All network calls go through `src/services/api.js`.

## Pages
| Route | Page | Backed by |
|---|---|---|
| `/` | Dashboard: zone count, high-risk/assessed/open-alert stats, risk distribution, 14-day trend, latest detections, recent alerts, weather summary (+ fetch for all zones), activity | `/api/dashboard/summary` |
| `/monitoring` | Image upload + preview, zone + confidence threshold, YOLO detection, annotated image, counts, per-box table, risk assessment from the detection, history | `/api/detection/*`, `/api/risk/predict` |
| `/risk` | Zone-wise risk table (Assess buttons), what-if form with validation, result with probabilities/features/explanation/out-of-range warning, feature importance, history | `/api/risk/*`, `/api/zones` |
| `/map` | Leaflet map of the 10 illustrative zones coloured by risk, zone panel (terrain, weather, detections, risk), terrain map tab | `/api/zones`, `/api/weather/current`, `/api/terrain/maps/*` |
| `/weather` | Current, forecast (1-16 d), historical (date-validated), API availability + live probe, charts, UTC/local timestamps, data-type tags | `/api/weather/*` |
| `/alerts` | Filterable/paginated alerts, evidence dialog, acknowledge/resolve with note, resolved alerts = history | `/api/alerts` |
| `/reports` | Generate 5 report types, preview, download CSV/JSON/Markdown | `/api/reports` |

Honesty rules built into the UI: no static values pose as results; every empty state says why; failures (API down, model unavailable, weather unavailable, missing inputs) show explicit messages; experimental/synthetic-label banners on detection, risk, alert and report pages; zones labelled illustrative; Open-Meteo attribution shown wherever weather appears.

## Windows PowerShell
```powershell
cd C:\Users\devik\Downloads\rockfall-system\frontend
npm install                      # first time only (about 1-2 minutes)
npm run dev                      # http://127.0.0.1:5173   (backend must be running on port 8000)
npm run build                    # production build -> dist\
npm test                         # 66 component/unit tests (no backend needed)
npm run test:integration         # real API calls against the running backend (needs backend up)
```
If the backend is not at http://127.0.0.1:8000 copy `.env.example` to `.env` and set `VITE_API_BASE_URL`.
Node 22.14 is supported (vite 8, vitest 5, jsdom 27.4.0 were chosen/pinned for it). `npm audit`: 0 vulnerabilities at build time.

## Tests (what they cover)
Unit (16): error normalisation, URL helpers, report download, feature-form / image / date validation. Page tests (50): navigation through all pages, API-connected pill, dashboard states, image validation + upload/detect/risk flow + model-unavailable error, risk what-if validation + results + pipeline errors, map rendering + zone panel + weather fetch, weather tabs + date validation + unavailable state + status probe, alert lifecycle + filters + pagination, report generation/validation/download/preview. Integration (10): the real `api.js` against a live backend: CORS preflight for GET/PATCH/POST from the Vite origin, zones/terrain, weather (data or clean 503), upload -> detection -> risk, alert acknowledge/resolve, reports and downloads.
