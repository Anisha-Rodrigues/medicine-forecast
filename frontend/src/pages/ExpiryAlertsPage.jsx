import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { MOCK_ALERTS } from "../mock/mockData";

export default function ExpiryAlertsPage() {
  const { isMock } = useAuth();
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    if (isMock) {
      setAlerts(MOCK_ALERTS);
      setLoading(false);
      return;
    }
    try {
      const res = await api.get("/expiry/alerts");
      setAlerts(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load expiry alerts");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [isMock]);

  const handleAction = async (batchId, actionType) => {
    setMsg("");
    setError("");
    try {
      if (isMock) {
        setAlerts((prev) => prev.filter((a) => a.batch_id !== batchId));
        setMsg(`Batch #${batchId} marked as ${actionType} [Mock].`);
        return;
      }
      await api.post(`/expiry/batches/${batchId}/action`, {
        action_type: actionType,
        notes: `Processed via Expiry Alerts UI (${actionType})`,
      });
      setMsg(`Batch #${batchId} marked as ${actionType}.`);
      await load();
    } catch (err) {
      setError(err.response?.data?.detail || "Action failed");
    }
  };

  return (
    <div className="card">
      <h2>Expiry Alerts (30 / 60 / 90 Day Bands)</h2>
      <p className="kpi-sub" style={{ marginBottom: 16 }}>
        Red = &le; 30 days, Amber = 31–60 days, Yellow = 61–90 days. Expired medicine is never sold or reused — only returned or disposed through authorised channels.
      </p>

      {msg && <div className="alert alert-success">{msg}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      {loading ? (
        <div>Loading expiry alerts...</div>
      ) : alerts.length === 0 ? (
        <div className="alert alert-info">No batches within the 90-day expiry window.</div>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Batch</th>
              <th>Medicine</th>
              <th>Qty</th>
              <th>Expiry Date</th>
              <th>Band &amp; Days Left</th>
              <th>Stock Value</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {alerts.map((a) => (
              <tr key={a.batch_id}>
                <td><strong>{a.batch_no || `#${a.batch_id}`}</strong></td>
                <td>{a.medicine_name}</td>
                <td>{a.quantity}</td>
                <td>{a.expiry_date}</td>
                <td>
                  <span className={`badge badge-${a.ui_band}`}>
                    {a.ui_band.toUpperCase()} — {a.days_left < 0 ? `${Math.abs(a.days_left)} days expired` : `${a.days_left} days left`}
                  </span>
                </td>
                <td>₹{a.stock_value.toLocaleString()}</td>
                <td style={{ display: "flex", gap: 6 }}>
                  <button className="btn btn-secondary" onClick={() => handleAction(a.batch_id, "returned")}>
                    Return
                  </button>
                  <button className="btn btn-danger" onClick={() => handleAction(a.batch_id, "disposed")}>
                    Dispose
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
