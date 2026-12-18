import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { MOCK_MEDICINES } from "../mock/mockData";

export default function InventoryPage() {
  const { isMock } = useAuth();
  const [items, setItems] = useState([]);
  const [batches, setBatches] = useState([]);
  const [lowOnly, setLowOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    if (isMock) {
      setItems(
        MOCK_MEDICINES.map((m) => ({
          medicine_id: m.medicine_id,
          name: m.name,
          category: m.category,
          unexpired_stock: m.total_unexpired_stock,
          expired_stock: 0,
          batch_count: 2,
          nearest_expiry: "2027-01-20",
          nearest_days_left: 47,
          nearest_band: "amber",
          stock_value: m.total_unexpired_stock * m.cost_price,
          reorder_point: 20,
          low_stock: m.total_unexpired_stock <= 20,
        }))
      );
      setLoading(false);
      return;
    }
    try {
      const [invRes, bRes] = await Promise.all([
        api.get(`/inventory?low_stock_only=${lowOnly}`),
        api.get("/inventory/batches"),
      ]);
      setItems(invRes.data);
      setBatches(bRes.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load inventory");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [isMock, lowOnly]);

  const handleCsvUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file || isMock) return;
    setError("");
    setMsg("");
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await api.post("/inventory/import-csv", fd);
      setMsg(`Imported ${res.data.imported_batches} batches from CSV.`);
      window.dispatchEvent(new Event("inventory-changed"));
      await load();
    } catch (err) {
      setError(err.response?.data?.detail || "CSV import failed");
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 14 }}>
          <h2 style={{ margin: 0 }}>Inventory Summary</h2>
          <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
            <label style={{ display: "flex", alignItems: "center", gap: 6, margin: 0 }}>
              <input type="checkbox" checked={lowOnly} onChange={(e) => setLowOnly(e.target.checked)} style={{ width: "auto" }} />
              Low stock only
            </label>
            {!isMock && (
              <label className="btn btn-secondary" style={{ margin: 0, cursor: "pointer" }}>
                Import Batches CSV
                <input type="file" accept=".csv" onChange={handleCsvUpload} style={{ display: "none" }} />
              </label>
            )}
          </div>
        </div>

        {msg && <div className="alert alert-success">{msg}</div>}
        {error && <div className="alert alert-error">{error}</div>}
        {loading ? (
          <div>Loading inventory...</div>
        ) : items.length === 0 ? (
          <div className="kpi-sub">No inventory items match this filter.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Medicine</th>
                <th>Unexpired Qty</th>
                <th>Reorder Pt</th>
                <th>Batches</th>
                <th>Earliest Expiry</th>
                <th>Value (₹)</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {items.map((it) => (
                <tr key={it.medicine_id}>
                  <td><strong>{it.name}</strong><div className="kpi-sub">{it.category}</div></td>
                  <td><strong>{it.unexpired_stock}</strong></td>
                  <td>{it.reorder_point ?? "-"}</td>
                  <td>{it.batch_count}</td>
                  <td>
                    {it.nearest_expiry ? `${it.nearest_expiry} (${it.nearest_days_left} days left)` : "-"}
                  </td>
                  <td>₹{it.stock_value.toLocaleString()}</td>
                  <td>
                    {it.low_stock ? (
                      <span className="badge badge-red">Low Stock</span>
                    ) : (
                      <span className="badge badge-ok">Healthy</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {batches.length > 0 && (
        <div className="card">
          <h3>Active &amp; Expired Batches ({batches.length})</h3>
          <table>
            <thead>
              <tr>
                <th>Batch No</th>
                <th>Medicine</th>
                <th>Qty</th>
                <th>Expiry Date</th>
                <th>Band</th>
              </tr>
            </thead>
            <tbody>
              {batches.slice(0, 25).map((b) => (
                <tr key={b.batch_id}>
                  <td>{b.batch_no}</td>
                  <td>{b.medicine_name}</td>
                  <td>{b.quantity}</td>
                  <td>{b.expiry_date}</td>
                  <td>
                    <span className={`badge badge-${b.band}`}>
                      {b.band.toUpperCase()} ({b.days_left} days left)
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
