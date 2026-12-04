import React from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", roles: ["owner", "staff"] },
  { to: "/sales", label: "Sales Entry (POS)", roles: ["owner", "staff"] },
  { to: "/stock-in", label: "Stock-In / Purchase", roles: ["owner", "staff"] },
  { to: "/inventory", label: "Inventory", roles: ["owner", "staff"] },
  { to: "/expiry", label: "Expiry Alerts", roles: ["owner", "staff"] },
  { to: "/forecast", label: "Demand Forecast", roles: ["owner", "staff"] },
  { to: "/reorder", label: "Reorder Advice", roles: ["owner", "staff"] },
  { to: "/medicines", label: "Medicines & Suppliers", roles: ["owner", "staff"] },
  { to: "/model-performance", label: "Model Performance", roles: ["owner", "staff"] },
];

export default function Layout() {
  const { user, isMock, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-badge">M</div>
          <div>
            <h1>Medelex</h1>
            <span>Pharmacy Forecasting</span>
          </div>
        </div>
        <nav className="nav-links">
          {NAV_ITEMS.filter((i) => !user || i.roles.includes(user.role)).map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
            >
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-footer">
          <div style={{ fontWeight: 600 }}>{user?.full_name}</div>
          <div style={{ color: "#94a3b8", fontSize: 12, marginBottom: 10 }}>
            Role: {user?.role?.toUpperCase()} {isMock ? "• Mock Mode" : "• Live API"}
          </div>
          <button className="btn btn-secondary" style={{ width: "100%" }} onClick={handleLogout}>
            Sign Out
          </button>
        </div>
      </aside>
      <div className="main-area">
        <header className="topbar">
          <div style={{ fontWeight: 600, fontSize: 15 }}>
            Pharmacy Operations &amp; ML Inventory Control
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <span className={`badge ${isMock ? "badge-amber" : "badge-ok"}`}>
              {isMock ? "Offline Mock Data" : "Connected to FastAPI"}
            </span>
          </div>
        </header>
        <main className="page-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
