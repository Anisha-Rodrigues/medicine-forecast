import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { MOCK_RECOMMENDATIONS } from "../mock/mockData";

export default function ReorderPage() {
  const { user, isMock } = useAuth();
  const isOwner = user?.role === "owner";
  const [recs, setRecs] = useState([]);
  const [onlyNeeded, setOnlyNeeded] = useState(false);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const load = async (refresh = false) => {
    setLoading(true);
    setError("");
    if (isMock) {
      setRecs(onlyNeeded ? MOCK_RECOMMENDATIONS.filter((r) => r.reorder_needed) : MOCK_RECOMMENDATIONS);
      setLoading(false);
      return;
    }
    try {
      const res = await api.get(`/recommendations?only_needed=${onlyNeeded}&refresh=${refresh}`);
      setRecs(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load recommendations");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(false);
  }, [isMock, onlyNeeded]);

  const decide = async (id, action) => {
    setMsg("");
    setError("");
    try {
      if (isMock) {
        setRecs((prev) =>
          prev.map((r) => (r.recommendation_id === id ? { ...r, status: action === "accept" ? "accepted" : "dismissed" } : r))
        );
        setMsg(`Recommendation #${id} ${action}ed [Mock].`);
        return;
      }
      const res = await api.post(`/recommendations/${id}/${action}`);
      setMsg(`Recommendation #${id} marked as ${res.data.status}.`);
      await load(false);
    } catch (err) {
      setError(err.response?.data?.detail || "Decision failed");
    }
  };

  return (
    <div className="card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 14 }}>
        <div>
          <h2 style={{ margin: 0 }}>Reorder Recommendations</h2>
          <div className="kpi-sub">
            Reorder point = forecast lead-time demand + 95% safety stock, capped by remaining shelf life.
          </div>
        </div>
        <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
          <label style={{ display: "flex", alignItems: "center", gap: 6, margin: 0 }}>
            <input type="checkbox" checked={onlyNeeded} onChange={(e) => setOnlyNeeded(e.target.checked)} style={{ width: "auto" }} />
            Needs reorder only
          </label>
          <button className="btn btn-secondary" onClick={() => load(true)}>Refresh from Stock</button>
        </div>
      </div>

      {!isOwner && (
        <div className="alert alert-info">
          Signed in as Staff: you can view reorder advice, while only the Owner can Accept or Dismiss orders.
        </div>
      )}
      {msg && <div className="alert alert-success">{msg}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      {loading ? (
        <div>Loading recommendations...</div>
      ) : recs.length === 0 ? (
        <div className="kpi-sub">No reorder recommendations found.</div>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Medicine</th>
              <th>Stock</th>
              <th>Reorder Pt</th>
              <th>Safety Stock</th>
              <th>Avg/Day</th>
              <th>Order Qty</th>
              <th>Cover</th>
              <th>Status</th>
              {isOwner && <th>Owner Decision</th>}
            </tr>
          </thead>
          <tbody>
            {recs.map((r) => (
              <tr key={r.recommendation_id}>
                <td><strong>{r.medicine_name}</strong></td>
                <td>{r.stock_position}</td>
                <td>{r.reorder_point}</td>
                <td>{r.safety_stock}</td>
                <td>{r.avg_daily_demand}</td>
                <td>
                  <strong>{r.suggested_order_qty}</strong>
                  {r.capped_by_shelf_life && <div className="kpi-sub">Shelf-life capped</div>}
                </td>
                <td>{r.days_of_cover != null ? `${r.days_of_cover}d` : "-"}</td>
                <td>
                  <span className={`badge ${r.status === "accepted" ? "badge-ok" : r.status === "dismissed" ? "badge-expired" : r.reorder_needed ? "badge-red" : "badge-amber"}`}>
                    {r.status}
                  </span>
                </td>
                {isOwner && (
                  <td style={{ display: "flex", gap: 6 }}>
                    <button
                      className="btn btn-primary"
                      disabled={r.status === "accepted"}
                      onClick={() => decide(r.recommendation_id, "accept")}
                    >
                      Accept
                    </button>
                    <button
                      className="btn btn-secondary"
                      disabled={r.status === "dismissed"}
                      onClick={() => decide(r.recommendation_id, "dismiss")}
                    >
                      Dismiss
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
