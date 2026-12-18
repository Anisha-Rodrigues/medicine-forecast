import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  Title,
  Tooltip,
  Legend,
} from "chart.js";
import { Bar } from "react-chartjs-2";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { MOCK_DASHBOARD } from "../mock/mockData";

ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend);

export default function DashboardPage() {
  const { user, isMock } = useAuth();
  const isOwner = user?.role === "owner";
  const [data, setData] = useState(null);
  const [topData, setTopData] = useState(null);
  const [windowDays, setWindowDays] = useState(30);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    if (isMock) {
      setData(MOCK_DASHBOARD);
      setTopData(MOCK_DASHBOARD.top_10_percent);
      setLoading(false);
      return;
    }
    api
      .get("/dashboard")
      .then((res) => {
        if (!active) return;
        setData(res.data);
        setTopData(res.data.top_10_percent || null);
      })
      .catch((err) => active && setError(err.response?.data?.detail || "Failed to load dashboard"))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [isMock]);

  const changeTopWindow = async (days) => {
    setWindowDays(days);
    if (isMock) return;
    try {
      const q = days ? `?window_days=${days}` : "?window_days=3650";
      const res = await api.get(`/dashboard/top-medicines${q}`);
      setTopData(res.data);
    } catch {
      // keep existing topData on transient error
    }
  };

  if (loading) return <div className="card">Loading dashboard metrics...</div>;
  if (error) return <div className="alert alert-error">{error}</div>;
  if (!data) return <div className="card">No dashboard data available.</div>;

  const { kpis, profit_impact, expiry_risk, replenishment_list, model_score } = data;
  const topItems = topData?.items || [];

  const topChartData = {
    labels: topItems.map((it) => it.medicine_name),
    datasets: [
      {
        label: "Units Sold",
        data: topItems.map((it) => it.units_sold),
        backgroundColor: "#0f766e",
        borderRadius: 6,
      },
    ],
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <h2 style={{ margin: 0 }}>Pharmacy Overview</h2>
        <div style={{ display: "flex", gap: 10 }}>
          {isOwner ? (
            <>
              <Link to="/forecast" className="btn btn-primary">Demand Forecast &amp; Models</Link>
              <Link to="/reorder" className="btn btn-secondary">Reorder Advice To Send</Link>
            </>
          ) : (
            <>
              <Link to="/sales" className="btn btn-primary">+ Quick Sale (FEFO)</Link>
              <Link to="/stock-in" className="btn btn-secondary">+ Receive Stock</Link>
            </>
          )}
        </div>
      </div>

      {/* Savings / Profit Impact Card */}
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

      {/* Top 10% Medicines Graph */}
      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 12 }}>
          <div>
            <h3 style={{ margin: 0 }}>Top 10% Best-Selling Medicines (Ranked by Sales Quantity)</h3>
            <div className="kpi-sub">
              Showing top <strong>{topData?.top_count ?? 0}</strong> of{" "}
              <strong>{topData?.total_medicines ?? 0}</strong> medicines (ceil 10%) •{" "}
              Total sales in window: <strong>{topData?.total_units_all?.toLocaleString() ?? 0}</strong> units
            </div>
          </div>
          <div style={{ display: "flex", gap: 6 }}>
            {[
              { label: "30 Days", val: 30 },
              { label: "90 Days", val: 90 },
              { label: "All Time", val: 3650 },
            ].map((opt) => (
              <button
                key={opt.label}
                type="button"
                className={`btn ${windowDays === opt.val ? "btn-primary" : "btn-secondary"}`}
                style={{ padding: "6px 12px", fontSize: 13 }}
                onClick={() => changeTopWindow(opt.val)}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>
        {topItems.length === 0 ? (
          <div className="alert alert-info" style={{ marginBottom: 0 }}>
            No sales records found for this period. Record sales via POS to populate the Top 10% Medicines graph.
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div style={{ height: 260 }}>
              <Bar
                data={topChartData}
                options={{
                  responsive: true,
                  maintainAspectRatio: false,
                  plugins: {
                    legend: { display: false },
                    tooltip: {
                      callbacks: {
                        afterLabel: (ctx) => {
                          const item = topItems[ctx.dataIndex];
                          return item ? `Share: ${item.share_pct}% • Revenue: ₹${item.revenue.toLocaleString()}` : "";
                        },
                      },
                    },
                  },
                  scales: { y: { beginAtZero: true } },
                }}
              />
            </div>
            <table>
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Medicine</th>
                  <th>Units Sold</th>
                  <th>Revenue</th>
                  <th>Share of Total Sales</th>
                </tr>
              </thead>
              <tbody>
                {topItems.map((it) => (
                  <tr key={it.medicine_id}>
                    <td><strong>#{it.rank}</strong></td>
                    <td>{it.medicine_name} {it.atc_code ? `(${it.atc_code})` : ""}</td>
                    <td><strong>{it.units_sold.toLocaleString()}</strong></td>
                    <td>₹{it.revenue.toLocaleString()}</td>
                    <td>{it.share_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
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
