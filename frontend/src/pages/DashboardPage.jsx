import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { MOCK_DASHBOARD } from "../mock/mockData";

export default function DashboardPage() {
  const { isMock } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    if (isMock) {
      setData(MOCK_DASHBOARD);
      setLoading(false);
      return;
    }
    api
      .get("/dashboard")
      .then((res) => active && setData(res.data))
      .catch((err) => active && setError(err.response?.data?.detail || "Failed to load dashboard"))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [isMock]);

  if (loading) return <div className="card">Loading dashboard metrics...</div>;
  if (error) return <div className="alert alert-error">{error}</div>;
  if (!data) return <div className="card">No dashboard data available.</div>;

  const { kpis, profit_impact, expiry_risk, replenishment_list, model_score } = data;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <h2 style={{ margin: 0 }}>Pharmacy Overview</h2>
        <div style={{ display: "flex", gap: 10 }}>
          <Link to="/sales" className="btn btn-primary">+ Quick Sale (FEFO)</Link>
          <Link to="/stock-in" className="btn btn-secondary">+ Receive Stock</Link>
        </div>
      </div>

      {/* Savings / Profit Impact Card (3 required figures) */}
      <div className="card savings-card">
        <div className="kpi-label">Rupee Impact &amp; Stock Savings Summary</div>
        <div className="grid grid-3" style={{ marginTop: 12 }}>
          <div>
            <div className="kpi-sub">Stock Expiring Within 90 Days</div>
            <div className="kpi-value">₹{profit_impact.stock_expiring_90d_value.toLocaleString()}</div>
            <div className="kpi-sub">Prioritize via FEFO rotation or distributor return</div>
          </div>
          <div>
            <div className="kpi-sub">Expired &amp; Returned This Month</div>
            <div className="kpi-value">₹{profit_impact.expired_and_returned_this_month_value.toLocaleString()}</div>
            <div className="kpi-sub">Tracked write-offs &amp; authorised returns</div>
          </div>
          <div>
            <div className="kpi-sub">Current Total Active Stock Value</div>
            <div className="kpi-value">₹{profit_impact.current_total_stock_value.toLocaleString()}</div>
            <div className="kpi-sub">Unexpired inventory at cost price</div>
          </div>
        </div>
      </div>

      <div className="grid grid-4">
        <div className="card">
          <div className="kpi-label">Active SKUs / Medicines</div>
          <div className="kpi-value">{kpis.total_medicines}</div>
          <div className="kpi-sub">{kpis.total_unexpired_units.toLocaleString()} unexpired units</div>
        </div>
        <div className="card">
          <div className="kpi-label">7-Day Sales</div>
          <div className="kpi-value">{kpis.sales_units_7d}</div>
          <div className="kpi-sub">₹{kpis.sales_revenue_7d.toLocaleString()} revenue</div>
        </div>
        <div className="card">
          <div className="kpi-label">Reorders Needed</div>
          <div className="kpi-value">{kpis.reorder_needed_count}</div>
          <div className="kpi-sub"><Link to="/reorder">Review recommendations</Link></div>
        </div>
        <div className="card">
          <div className="kpi-label">Model 7-Day WAPE</div>
          <div className="kpi-value">
            {model_score.best_validation_wape_7d != null
              ? `${(model_score.best_validation_wape_7d * 100).toFixed(1)}%`
              : "N/A"}
          </div>
          <div className="kpi-sub">
            Best val: {model_score.best_validation_model || "-"} ({model_score.model_version})
          </div>
        </div>
      </div>

      <div className="grid grid-2">
        <div className="card">
          <h3>Expiry Risk Bands</h3>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 14 }}>
            <span className="badge badge-expired">Expired: {expiry_risk.expired}</span>
            <span className="badge badge-red">Red (&le;30d): {expiry_risk.red}</span>
            <span className="badge badge-amber">Amber (31–60d): {expiry_risk.amber}</span>
            <span className="badge badge-yellow">Yellow (61–90d): {expiry_risk.yellow}</span>
            <span className="badge badge-ok">OK (&gt;90d): {expiry_risk.ok}</span>
          </div>
          <Link to="/expiry" className="btn btn-secondary">Open Expiry Alerts</Link>
        </div>

        <div className="card">
          <h3>Top Replenishment Needs</h3>
          {replenishment_list.length === 0 ? (
            <div className="kpi-sub">All medicines have sufficient stock cover.</div>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Medicine</th>
                  <th>Stock</th>
                  <th>Order Qty</th>
                  <th>Cover</th>
                </tr>
              </thead>
              <tbody>
                {replenishment_list.slice(0, 5).map((r) => (
                  <tr key={r.recommendation_id}>
                    <td>{r.medicine_name}</td>
                    <td>{r.stock_position}</td>
                    <td><strong>{r.suggested_order_qty}</strong></td>
                    <td>{r.days_of_cover != null ? `${r.days_of_cover}d` : "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
