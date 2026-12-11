import { Suspense, lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";
const Dashboard = lazy(() => import("./pages/Dashboard"));
const ImageMonitoring = lazy(() => import("./pages/ImageMonitoring"));
const RiskAnalysis = lazy(() => import("./pages/RiskAnalysis"));
const GeoMonitoring = lazy(() => import("./pages/GeoMonitoring"));
const WeatherMonitoring = lazy(() => import("./pages/WeatherMonitoring"));
const Alerts = lazy(() => import("./pages/Alerts"));
const Reports = lazy(() => import("./pages/Reports"));

export default function App() {
  return (
    <Suspense fallback={<Loading />}>
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="monitoring" element={<ImageMonitoring />} />
        <Route path="risk" element={<RiskAnalysis />} />
        <Route path="map" element={<GeoMonitoring />} />
        <Route path="weather" element={<WeatherMonitoring />} />
        <Route path="alerts" element={<Alerts />} />
        <Route path="reports" element={<Reports />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
    </Suspense>
  );
}
