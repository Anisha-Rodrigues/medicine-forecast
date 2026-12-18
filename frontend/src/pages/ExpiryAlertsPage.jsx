import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { MOCK_ALERTS, MOCK_RETURNS } from "../mock/mockData";

export default function ExpiryAlertsPage() {
  const { isMock } = useAuth();
  const [alerts, setAlerts] = useState([]);
  const [returnsList, setReturnsList] = useState([]);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    if (isMock) {
      setAlerts(MOCK_ALERTS);
      setReturnsList(MOCK_RETURNS);
      setLoading(false);
      return;
    }
    try {
      const [aRes, rRes] = await Promise.all([api.get("/expiry/alerts"), api.get("/expiry/returns")]);
      setAlerts(aRes.data);
      setReturnsList(rRes.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load expiry alerts");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [isMock]);

  const handleAction = async (alertItem, actionType) => {
    setMsg("");
    setError("");
    if (actionType === "returned" && !alertItem.return_eligible) {
      setError(alertItem.return_ineligible_reason || "This batch is not eligible for supplier return.");
      return;
    }
    try {
      if (isMock) {
        setAlerts((prev) => prev.filter((a) => a.batch_id !== alertItem.batch_id));
        if (actionType === "returned") {
          setReturnsList((prev) => [
            {
              return_id: Date.now(),
              batch_no: alertItem.batch_no,
              medicine_name: alertItem.medicine_name,
              supplier_name: alertItem.supplier_name,
              supplier_phone: alertItem.supplier_phone,
              supplier_address: alertItem.supplier_address,
              quantity: alertItem.quantity,
              total_value: alertItem.stock_value,
              status: "requested",
              created_at: new Date().toISOString(),
            },
            ...prev,
          ]);
        }
        setMsg(`Batch ${alertItem.batch_no} marked as ${actionType} [Mock].`);
        window.dispatchEvent(new Event("inventory-changed"));
        return;
      }
      const res = await api.post(`/expiry/batches/${alertItem.batch_id}/action`, {
        action_type: actionType,
        notes: `Processed via Expiry Alerts UI (${actionType})`,
      });
      setMsg(
        actionType === "returned"
          ? `Return request #${res.data.return_id} submitted to ${res.data.supplier_name} for batch ${alertItem.batch_no}.`
          : `Batch ${alertItem.batch_no} marked as disposed.`
      );
      window.dispatchEvent(new Event("inventory-changed"));
      await load();
    } catch (err) {
      setError(err.response?.data?.detail || "Action failed");
    }
  };

  const handleUpdateReturnStatus = async (returnId, status) => {
    setMsg("");
    setError("");
    try {
      if (isMock) {
        setReturnsList((prev) => prev.map((r) => (r.return_id === returnId ? { ...r, status } : r)));
        setMsg(`Return request #${returnId} updated to ${status} [Mock].`);
        return;
      }
      await api.patch(`/expiry/returns/${returnId}`, { status });
      setMsg(`Return request #${returnId} updated to ${status}.`);
      await load();
    } catch (err) {
      setError(err.response?.data?.detail || "Could not update return status");
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <div className="card">
        <h2>Expiry Alerts &amp; Supplier Return Eligibility</h2>
        <p className="kpi-sub" style={{ marginBottom: 16 }}>
          Red = &le; 30 days, Amber = 31–60 days, Yellow = 61–90 days. Expired medicine is never sold or reused — supplier return eligibility and Kankanady, Mangaluru distributor details are checked before submitting return requests.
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
                <th>Batch &amp; Medicine</th>
                <th>Qty / Value</th>
                <th>Expiry &amp; Band</th>
                <th>Supplier Details (Contact &amp; Address)</th>
                <th>Return Eligibility</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {alerts.map((a) => (
                <tr key={a.batch_id}>
                  <td>
                    <strong>{a.batch_no || `#${a.batch_id}`}</strong>
                    <div className="kpi-sub">{a.medicine_name}</div>
                  </td>
                  <td>
                    <strong>{a.quantity}</strong>
                    <div className="kpi-sub">₹{a.stock_value.toLocaleString()}</div>
                  </td>
                  <td>
                    <div>{a.expiry_date}</div>
                    <span className={`badge badge-${a.ui_band}`}>
                      {a.ui_band.toUpperCase()} —{" "}
                      {a.days_left < 0 ? `${Math.abs(a.days_left)}d expired` : `${a.days_left}d left`}
                    </span>
                  </td>
                  <td style={{ maxWidth: 280 }}>
                    {a.supplier_missing ? (
                      <span className="badge badge-amber">Missing Supplier Info</span>
                    ) : (
                      <>
                        <strong>{a.supplier_name}</strong>
                        {a.supplier_phone && <div className="kpi-sub">Ph: {a.supplier_phone}</div>}
                        {a.supplier_address && <div className="kpi-sub">{a.supplier_address}</div>}
                      </>
                    )}
                  </td>
                  <td style={{ maxWidth: 240 }}>
                    {a.return_eligible ? (
                      <>
                        <span className="badge badge-ok">Eligible for Return</span>
                        <div className="kpi-sub">
                          {a.accepts_expired_returns
                            ? `Post-expiry window: ${a.return_window_days}d`
                            : "Pre-expiry return eligible"}
                        </div>
                      </>
                    ) : (
                      <>
                        <span className="badge badge-red">Not Eligible</span>
                        <div className="kpi-sub">{a.return_ineligible_reason}</div>
                      </>
                    )}
                  </td>
                  <td style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <button
                      className="btn btn-secondary"
                      disabled={!a.return_eligible}
                      title={a.return_ineligible_reason || "Create supplier return request"}
                      onClick={() => handleAction(a, "returned")}
                    >
                      Request Return
                    </button>
                    <button className="btn btn-danger" onClick={() => handleAction(a, "disposed")}>
                      Dispose
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="card">
        <h3>Expired &amp; Near-Expiry Return Requests ({returnsList.length})</h3>
        {returnsList.length === 0 ? (
          <div className="kpi-sub">No return requests recorded yet.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Return ID</th>
                <th>Batch / Medicine</th>
                <th>Supplier &amp; Address</th>
                <th>Qty / Value</th>
                <th>Status</th>
                <th>Track Status</th>
              </tr>
            </thead>
            <tbody>
              {returnsList.map((r) => (
                <tr key={r.return_id}>
                  <td>#{r.return_id}</td>
                  <td>
                    <strong>{r.batch_no}</strong>
                    <div className="kpi-sub">{r.medicine_name}</div>
                  </td>
                  <td style={{ maxWidth: 280 }}>
                    <strong>{r.supplier_name}</strong>
                    {r.supplier_phone && <div className="kpi-sub">Ph: {r.supplier_phone}</div>}
                    {r.supplier_address && <div className="kpi-sub">{r.supplier_address}</div>}
                  </td>
                  <td>
                    {r.quantity} units
                    <div className="kpi-sub">₹{Number(r.total_value).toLocaleString()}</div>
                  </td>
                  <td>
                    <span
                      className={`badge ${
                        r.status === "completed"
                          ? "badge-ok"
                          : r.status === "rejected"
                          ? "badge-red"
                          : "badge-amber"
                      }`}
                    >
                      {r.status}
                    </span>
                  </td>
                  <td style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    {r.status === "requested" && (
                      <button
                        className="btn btn-secondary"
                        onClick={() => handleUpdateReturnStatus(r.return_id, "approved")}
                      >
                        Approve
                      </button>
                    )}
                    {(r.status === "requested" || r.status === "approved") && (
                      <button
                        className="btn btn-primary"
                        onClick={() => handleUpdateReturnStatus(r.return_id, "completed")}
                      >
                        Mark Completed
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
