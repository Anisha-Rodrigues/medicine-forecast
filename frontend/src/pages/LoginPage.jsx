import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState("owner");
  const [password, setPassword] = useState("owner123");
  const [useMock, setUseMock] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(username, password, useMock);
      navigate("/");
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Could not sign in. Start FastAPI backend or tick 'Use offline mock data'."
      );
    } finally {
      setLoading(false);
    }
  };

  const quickFill = (u, p) => {
    setUsername(u);
    setPassword(p);
  };

  return (
    <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 20 }}>
      <div className="card" style={{ width: "100%", maxWidth: 420 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 16 }}>
          <div className="brand-badge" style={{ color: "#fff" }}>M</div>
          <div>
            <h2 style={{ margin: 0 }}>Medelex Pharmacy</h2>
            <div className="kpi-sub">Demand Forecasting &amp; FEFO Inventory</div>
          </div>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="form-row">
            <label htmlFor="username">Username</label>
            <input
              id="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
            />
          </div>
          <div className="form-row">
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          <div className="form-row" style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <input
              id="mock"
              type="checkbox"
              checked={useMock}
              onChange={(e) => setUseMock(e.target.checked)}
              style={{ width: "auto" }}
            />
            <label htmlFor="mock" style={{ margin: 0, fontWeight: 500 }}>
              Use offline mock data (no backend required)
            </label>
          </div>
          <button className="btn btn-primary btn-lg" style={{ width: "100%" }} disabled={loading}>
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <div style={{ marginTop: 18, paddingTop: 14, borderTop: "1px solid var(--border)" }}>
          <div className="kpi-sub" style={{ marginBottom: 8 }}>Demo accounts:</div>
          <div style={{ display: "flex", gap: 8 }}>
            <button type="button" className="btn btn-secondary" style={{ flex: 1 }} onClick={() => quickFill("owner", "owner123")}>
              Owner (owner)
            </button>
            <button type="button" className="btn btn-secondary" style={{ flex: 1 }} onClick={() => quickFill("staff", "staff123")}>
              Staff (staff)
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
