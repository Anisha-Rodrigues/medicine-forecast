import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { MOCK_RECOMMENDATIONS } from "../mock/mockData";

export default function ReorderPage() {
  const { user, isMock } = useAuth();
  const isOwner = user?.role === "owner";
  const [recs, setRecs] = useState([]);
  const [onlyNeeded, setOnlyNeeded] = useState(false);
  const [showAllForStaff, setShowAllForStaff] = useState(false);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const load = async (refresh = false) => {
    setLoading(true);
    setError("");
    if (isMock) {
      let list = MOCK_RECOMMENDATIONS;
      if (!isOwner && !showAllForStaff) list = list.filter((r) => r.sent_to_staff);
      if (onlyNeeded) list = list.filter((r) => r.reorder_needed);
      setRecs(list);
      setLoading(false);
      return;
    }
    try {
      const sentParam = !isOwner && !showAllForStaff ? "&sent_only=true" : "";
      const res = await api.get(`/recommendations?only_needed=${onlyNeeded}&refresh=${refresh}${sentParam}`);
      setRecs(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load recommendations");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(false);
  }, [isMock, onlyNeeded, showAllForStaff, isOwner]);

  const ownerAction = async (id, action) => {
    setMsg("");
    setError("");
    try {
      if (isMock) {
        setRecs((prev) =>
          prev.map((r) => {
            if (r.recommendation_id !== id) return r;
            if (action === "send") return { ...r, status: "accepted", sent_to_staff: true };
            return { ...r, status: action === "accept" ? "accepted" : "dismissed" };
          })
        );
        setMsg(`Recommendation #${id} updated (${action}) [Mock].`);
        return;
      }
      const res = await api.post(`/recommendations/${id}/${action}`);
      setMsg(
        action === "send"
          ? `Recommendation #${id} sent to Staff for ordering.`
          : `Recommendation #${id} marked as ${res.data.status}.`
      );
      await load(false);
    } catch (err) {
      setError(err.response?.data?.detail || "Action failed");
    }
  };

  const staffReceive = async (id) => {
    setMsg("");
    setError("");
    try {
      if (isMock) {
        setRecs((prev) =>
          prev.map((r) => (r.recommendation_id === id ? { ...r, staff_acknowledged: true } : r))
        );
        setMsg(`Reorder advice #${id} marked as received [Mock].`);
        return;
      }
      await api.post(`/recommendations/${id}/receive`, { staff_note: "Received for procurement" });
      setMsg(`Reorder advice #${id} acknowledged as received.`);
      await load(false);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to acknowledge reorder advice");
    }
  };

  return (
    <div className="card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 14 }}>
        <div>
          <h2 style={{ margin: 0 }}>
            {isOwner ? "Reorder Advice To Send (Owner)" : "Reorder Advice To Receive (Staff)"}
          </h2>
          <div className="kpi-sub">
            {isOwner
              ? "Review forecast-based reorder points, accept/dismiss quantities, and send approved orders to Staff."
              : "View purchase orders sent by the Owner and mark them received once placed with the supplier."}
          </div>
        </div>
        <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <label style={{ display: "flex", alignItems: "center", gap: 6, margin: 0 }}>
            <input type="checkbox" checked={onlyNeeded} onChange={(e) => setOnlyNeeded(e.target.checked)} style={{ width: "auto" }} />
            Needs reorder only
          </label>
          {!isOwner && (
            <label style={{ display: "flex", alignItems: "center", gap: 6, margin: 0 }}>
              <input
                type="checkbox"
                checked={showAllForStaff}
                onChange={(e) => setShowAllForStaff(e.target.checked)}
                style={{ width: "auto" }}
              />
              Show unsent recommendations
            </label>
          )}
          <button className="btn btn-secondary" onClick={() => load(true)}>Refresh from Stock</button>
        </div>
      </div>

      {msg && <div className="alert alert-success">{msg}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      {loading ? (
        <div>Loading recommendations...</div>
      ) : recs.length === 0 ? (
        <div className="alert alert-info">
          {isOwner
            ? "No reorder recommendations found."
            : "No reorder advice has been sent by the Owner yet."}
        </div>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Medicine &amp; Supplier</th>
              <th>Stock / Reorder Pt</th>
              <th>Avg/Day</th>
              <th>Order Qty</th>
              <th>Cover</th>
              <th>Status</th>
              <th>{isOwner ? "Owner Decision & Send" : "Receive Advice"}</th>
            </tr>
          </thead>
          <tbody>
            {recs.map((r) => (
              <tr key={r.recommendation_id}>
                <td>
                  <strong>{r.medicine_name}</strong>
                  <div className="kpi-sub">
                    {r.supplier_name ? `${r.supplier_name}${r.supplier_phone ? ` • ${r.supplier_phone}` : ""}` : "No supplier assigned"}
                  </div>
                </td>
                <td>
                  <strong>{r.stock_position}</strong> / {r.reorder_point}
                  <div className="kpi-sub">Safety: {r.safety_stock}</div>
                </td>
                <td>{r.avg_daily_demand}</td>
                <td>
                  <strong>{r.suggested_order_qty}</strong>
                  {r.capped_by_shelf_life && <div className="kpi-sub">Shelf-life capped</div>}
                </td>
                <td>{r.days_of_cover != null ? `${r.days_of_cover}d` : "-"}</td>
                <td>
                  <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span
                      className={`badge ${
                        r.status === "accepted"
                          ? "badge-ok"
                          : r.status === "dismissed"
                          ? "badge-expired"
                          : r.reorder_needed
                          ? "badge-red"
                          : "badge-amber"
                      }`}
                    >
                      {r.status}
                    </span>
                    {r.sent_to_staff && (
                      <span className={`badge ${r.staff_acknowledged ? "badge-ok" : "badge-amber"}`}>
                        {r.staff_acknowledged ? "Staff Received" : "Sent to Staff"}
                      </span>
                    )}
                  </div>
                </td>
                <td>
                  {isOwner ? (
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      <button
                        className="btn btn-secondary"
                        disabled={r.status === "accepted"}
                        onClick={() => ownerAction(r.recommendation_id, "accept")}
                      >
                        Accept
                      </button>
                      <button
                        className="btn btn-primary"
                        disabled={r.status === "dismissed" || r.sent_to_staff}
                        onClick={() => ownerAction(r.recommendation_id, "send")}
                      >
                        {r.sent_to_staff ? "Sent" : "Send to Staff"}
                      </button>
                      <button
                        className="btn btn-secondary"
                        disabled={r.status === "dismissed"}
                        onClick={() => ownerAction(r.recommendation_id, "dismiss")}
                      >
                        Dismiss
                      </button>
                    </div>
                  ) : r.sent_to_staff ? (
                    <button
                      className="btn btn-primary"
                      disabled={r.staff_acknowledged}
                      onClick={() => staffReceive(r.recommendation_id)}
                    >
                      {r.staff_acknowledged ? "Received" : "Mark Received"}
                    </button>
                  ) : (
                    <span className="kpi-sub">Awaiting Owner send</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
