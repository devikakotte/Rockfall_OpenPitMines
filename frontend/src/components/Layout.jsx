import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { Activity, Bell, CloudSun, FileText, Image as ImageIcon, LayoutDashboard, Map as MapIcon, Menu, Mountain, ShieldAlert } from "lucide-react";
import { getHealth, getAlerts } from "../services/api";
import { OpenMeteoAttribution } from "./ui";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/monitoring", label: "Image Monitoring", icon: ImageIcon },
  { to: "/risk", label: "Risk Analysis", icon: Activity },
  { to: "/map", label: "Geospatial", icon: MapIcon },
  { to: "/weather", label: "Weather", icon: CloudSun },
  { to: "/alerts", label: "Alerts", icon: Bell, badge: true },
  { to: "/reports", label: "Reports", icon: FileText },
];
const TITLES = { "/": "Dashboard", "/monitoring": "Image Monitoring", "/risk": "Risk Analysis", "/map": "Geospatial Monitoring", "/weather": "Weather Monitoring", "/alerts": "Alert Management", "/reports": "Reports" };

export default function Layout() {
  const [open, setOpen] = useState(false); const [health, setHealth] = useState(null); const [openAlerts, setOpenAlerts] = useState(0); const loc = useLocation();
  useEffect(() => { setOpen(false); }, [loc.pathname]);
  useEffect(() => {
    let alive = true;
    const poll = async () => {
      try { const h = await getHealth(); if (alive) setHealth({ ok: true, h }); } catch { if (alive) setHealth({ ok: false }); }
      try { const a = await getAlerts({ status: "open", limit: 1 }); if (alive) setOpenAlerts(a.total || 0); } catch { /* shown via health pill */ }
    };
    poll(); const t = setInterval(poll, 30000); return () => { alive = false; clearInterval(t); };
  }, []);
  const comps = health?.h?.components;
  const tip = comps ? `DB: ${comps.database.configured ? "configured" : "NOT configured"} · YOLO weights: ${comps.yolo_model.weights_present ? "yes" : "no"} · ultralytics: ${comps.yolo_model.ultralytics_installed ? "yes" : "no"} · risk model: ${comps.risk_model.model_present ? "yes" : "no"}` : "";
  return (
    <div className="app">
      <aside className={`sidebar ${open ? "open" : ""}`} aria-label="Sidebar">
        <div className="brand"><div className="brand-mark"><Mountain size={20} /></div><div><div className="brand-title">RockGuard</div><div className="brand-sub">Phase 1 · Ramagundam study area</div></div></div>
        <nav className="nav" aria-label="Main navigation">
          {NAV.map(({ to, label, icon: Icon, end, badge }) => (
            <NavLink key={to} to={to} end={end} className={({ isActive }) => (isActive ? "active" : "")}><Icon size={18} />{label}{badge && openAlerts > 0 && <span className="nav-badge" aria-label={`${openAlerts} open alerts`}>{openAlerts}</span>}</NavLink>
          ))}
        </nav>
        <div className="side-foot">Experimental prototype. Not a certified safety system.<br /><a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Weather data by Open-Meteo.com</a></div>
      </aside>
      <div className={`scrim ${open ? "show" : ""}`} onClick={() => setOpen(false)} />
      <div className="main">
        <header className="topbar">
          <button className="menu-btn" aria-label="Open menu" onClick={() => setOpen(true)}><Menu size={22} /></button>
          <span className="title">{TITLES[loc.pathname] || "RockGuard"}</span>
          <span className="spacer" />
          <span className="exp-tag hide-sm"><ShieldAlert size={11} style={{ verticalAlign: -1 }} /> EXPERIMENTAL</span>
          <span className={`status-pill ${health ? (health.ok ? "ok" : "bad") : ""}`} title={tip}><span className="dot" />{health ? (health.ok ? "API connected" : "API unreachable") : "Connecting…"}</span>
        </header>
        <main className="content"><Outlet /></main>
        <footer className="footer"><OpenMeteoAttribution /> · Map © OpenStreetMap contributors · Terrain: Copernicus GLO-30 DSM · Zones are illustrative, not surveyed mine boundaries.</footer>
      </div>
    </div>
  );
}
