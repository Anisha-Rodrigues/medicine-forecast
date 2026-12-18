import React, { useCallback, useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { MOCK_MEDICINES } from "../mock/mockData";

const OWNER_NAV = [
  { to: "/", label: "Dashboard" },
  { to: "/forecast", label: "Demand Forecast" },
  { to: "/reorder", label: "Reorder Advice To Send" },
  { to: "/expiry", label: "Expiry Alerts" },
  { to: "/inventory", label: "Inventory" },
  { to: "/medicines", label: "Medicine Suppliers" },
  { to: "/accounts", label: "Accounts" },
];

const STAFF_NAV = [
  { to: "/", label: "Dashboard" },
  { to: "/sales", label: "Sales Entry (POS)" },
  { to: "/reorder", label: "Reorder Advice To Receive" },
  { to: "/expiry", label: "Expiry Alerts" },
  { to: "/inventory", label: "Inventory" },
  { to: "/stock-in", label: "Stock-In" },
];

function playLowStockBeep(audioCtxRef) {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return false;
    if (!audioCtxRef.current) {
      audioCtxRef.current = new Ctx();
    }
    const ctx = audioCtxRef.current;
    if (ctx.state === "suspended") {
      ctx.resume().catch(() => {});
    }
    if (ctx.state !== "running") return false;

    const now = ctx.currentTime;
    const playTone = (freq, startOffset, duration) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, now + startOffset);
      gain.gain.setValueAtTime(0.001, now + startOffset);
      gain.gain.exponentialRampToValueAtTime(0.18, now + startOffset + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, now + startOffset + duration);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + startOffset);
      osc.stop(now + startOffset + duration);
    };
    playTone(880, 0, 0.16);
    playTone(1174.66, 0.18, 0.22);
    return true;
  } catch {
    return false;
  }
}

export default function Layout() {
  const { user, isMock, logout } = useAuth();
  const navigate = useNavigate();
  const navItems = user?.role === "owner" ? OWNER_NAV : STAFF_NAV;

  const [lowItems, setLowItems] = useState([]);
  const [acknowledgedIds, setAcknowledgedIds] = useState(() => new Set());
  const [soundEnabled, setSoundEnabled] = useState(true);
  const [audioUnlocked, setAudioUnlocked] = useState(false);
  const notifiedIdsRef = useRef(new Set());
  const audioCtxRef = useRef(null);

  const checkLowStock = useCallback(async () => {
    try {
      let items = [];
      if (isMock) {
        items = MOCK_MEDICINES.filter((m) => m.total_unexpired_stock <= 15).map((m) => ({
          medicine_id: m.medicine_id,
          name: m.name,
          unexpired_stock: m.total_unexpired_stock,
          reorder_point: 20,
        }));
      } else {
        const res = await api.get("/inventory?low_stock_only=true");
        items = res.data || [];
      }

      const activeIds = new Set(items.map((i) => i.medicine_id));

      // Reset notified & acknowledged tracking for items that have been replenished above reorder point
      for (const id of Array.from(notifiedIdsRef.current)) {
        if (!activeIds.has(id)) {
          notifiedIdsRef.current.delete(id);
        }
      }
      setAcknowledgedIds((prev) => {
        const next = new Set();
        for (const id of prev) {
          if (activeIds.has(id)) next.add(id);
        }
        return next.size === prev.size ? prev : next;
      });

      const newlyLow = items.filter((i) => !notifiedIdsRef.current.has(i.medicine_id));
      if (newlyLow.length > 0) {
        newlyLow.forEach((i) => notifiedIdsRef.current.add(i.medicine_id));
        if (soundEnabled) {
          const played = playLowStockBeep(audioCtxRef);
          if (played) setAudioUnlocked(true);
        }
      }
      setLowItems(items);
    } catch {
      // ignore transient polling errors
    }
  }, [isMock, soundEnabled]);

  useEffect(() => {
    checkLowStock();
    const timer = setInterval(checkLowStock, 30000);
    const onInvChange = () => checkLowStock();
    window.addEventListener("inventory-changed", onInvChange);
    return () => {
      clearInterval(timer);
      window.removeEventListener("inventory-changed", onInvChange);
    };
  }, [checkLowStock]);

  const handleToggleSound = () => {
    if (!soundEnabled) {
      setSoundEnabled(true);
      const ok = playLowStockBeep(audioCtxRef);
      setAudioUnlocked(ok);
    } else {
      setSoundEnabled(false);
    }
  };

  const handleTestSound = () => {
    setSoundEnabled(true);
    const ok = playLowStockBeep(audioCtxRef);
    setAudioUnlocked(ok);
  };

  const acknowledgeOne = (medId) => {
    setAcknowledgedIds((prev) => new Set(prev).add(medId));
  };

  const acknowledgeAll = () => {
    setAcknowledgedIds(new Set(lowItems.map((i) => i.medicine_id)));
  };

  const unacknowledged = lowItems.filter((i) => !acknowledgedIds.has(i.medicine_id));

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
          {navItems.map((item) => (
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
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            {lowItems.length > 0 && (
              <span className="badge badge-red">
                Low Stock: {unacknowledged.length} active ({lowItems.length} total)
              </span>
            )}
            <button
              type="button"
              className="btn btn-secondary"
              style={{ padding: "6px 10px", fontSize: 12 }}
              onClick={handleToggleSound}
            >
              {soundEnabled ? "Sound Alerts: ON" : "Sound Alerts: MUTED"}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              style={{ padding: "6px 10px", fontSize: 12 }}
              onClick={handleTestSound}
              title="Enable browser audio and test low-stock alert chime"
            >
              {audioUnlocked ? "Test Chime" : "Enable / Test Sound"}
            </button>
            <span className={`badge ${isMock ? "badge-amber" : "badge-ok"}`}>
              {isMock ? "Offline Mock Data" : "Connected to FastAPI"}
            </span>
          </div>
        </header>

        {unacknowledged.length > 0 && (
          <div
            className="alert alert-error"
            style={{
              margin: "16px 24px 0",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: 10,
            }}
          >
            <div>
              <strong>Low Stock Alert ({unacknowledged.length}):</strong>{" "}
              {unacknowledged
                .slice(0, 4)
                .map((m) => `${m.name} (${m.unexpired_stock}/${m.reorder_point ?? "-"})`)
                .join(" • ")}
              {unacknowledged.length > 4 ? ` • +${unacknowledged.length - 4} more` : ""}
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {unacknowledged.slice(0, 2).map((m) => (
                <button
                  key={m.medicine_id}
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: "4px 10px", fontSize: 12 }}
                  onClick={() => acknowledgeOne(m.medicine_id)}
                >
                  Ack {m.name.split(" ")[0]}
                </button>
              ))}
              <button
                type="button"
                className="btn btn-primary"
                style={{ padding: "4px 10px", fontSize: 12 }}
                onClick={acknowledgeAll}
              >
                Acknowledge All
              </button>
            </div>
          </div>
        )}

        <main className="page-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
