import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { MOCK_MEDICINES, MOCK_SUPPLIERS } from "../mock/mockData";

export default function StockInPage() {
  const { isMock } = useAuth();
  const [medicines, setMedicines] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [purchases, setPurchases] = useState([]);
  const [form, setForm] = useState({
    medicine_id: "",
    supplier_id: "",
    batch_no: "",
    quantity: 50,
    unit_cost: "",
    expiry_date: "",
    notes: "",
  });
  const [ocrText, setOcrText] = useState("");
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    if (isMock) {
      setMedicines(MOCK_MEDICINES);
      setSuppliers(MOCK_SUPPLIERS);
      return;
    }
    const [mRes, sRes, pRes] = await Promise.all([
      api.get("/medicines"),
      api.get("/suppliers"),
      api.get("/purchases?limit=15"),
    ]);
    setMedicines(mRes.data);
    setSuppliers(sRes.data);
    setPurchases(pRes.data);
    if (mRes.data.length && !form.medicine_id) {
      setForm((f) => ({ ...f, medicine_id: String(mRes.data[0].medicine_id) }));
    }
  };

  useEffect(() => {
    load().catch(() => setError("Failed to load stock-in options"));
  }, [isMock]);

  const handleParseOcr = async () => {
    setError("");
    try {
      if (isMock) {
        setForm((f) => ({ ...f, expiry_date: "2027-06-30" }));
        setMsg("Parsed expiry date: 2027-06-30 (Mock)");
        return;
      }
      const res = await api.post("/expiry/parse", { text: ocrText });
      setForm((f) => ({ ...f, expiry_date: res.data.expiry_date }));
      setMsg(`Parsed expiry date: ${res.data.expiry_date}`);
    } catch (err) {
      setError(err.response?.data?.detail || "Could not parse date from text");
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setMsg("");
    try {
      if (isMock) {
        setMsg(`Batch ${form.batch_no} received (${form.quantity} units) [Mock].`);
        return;
      }
      const res = await api.post("/purchases", {
        medicine_id: Number(form.medicine_id),
        supplier_id: form.supplier_id ? Number(form.supplier_id) : null,
        batch_no: form.batch_no,
        quantity: Number(form.quantity),
        unit_cost: form.unit_cost ? Number(form.unit_cost) : null,
        expiry_date: form.expiry_date,
        notes: form.notes || null,
      });
      setMsg(`Batch ${res.data.batch_no} saved (${res.data.quantity} units of ${res.data.medicine_name}).`);
      setForm((f) => ({ ...f, batch_no: "", quantity: 50, notes: "" }));
      window.dispatchEvent(new Event("inventory-changed"));
      await load();
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to record purchase");
    }
  };

  return (
    <div className="grid grid-2">
      <div className="card">
        <h2>Stock-In / Receive Batch</h2>
        {msg && <div className="alert alert-success">{msg}</div>}
        {error && <div className="alert alert-error">{error}</div>}

        <div className="form-row" style={{ background: "var(--surface-alt)", padding: 12, borderRadius: 8 }}>
          <label>Optional: Extract Expiry Date from Label / OCR Text</label>
          <div style={{ display: "flex", gap: 8 }}>
            <input
              placeholder="e.g. EXP 08/2027 or EXP MAR 27"
              value={ocrText}
              onChange={(e) => setOcrText(e.target.value)}
            />
            <button type="button" className="btn btn-secondary" onClick={handleParseOcr}>
              Parse Date
            </button>
          </div>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="form-row">
            <label>Medicine</label>
            <select
              value={form.medicine_id}
              onChange={(e) => setForm({ ...form, medicine_id: e.target.value })}
              required
            >
              <option value="">Select medicine...</option>
              {medicines.map((m) => (
                <option key={m.medicine_id} value={m.medicine_id}>
                  {m.name} ({m.atc_code || m.category})
                </option>
              ))}
            </select>
          </div>
          <div className="form-row">
            <label>Supplier</label>
            <select
              value={form.supplier_id}
              onChange={(e) => setForm({ ...form, supplier_id: e.target.value })}
            >
              <option value="">Default medicine supplier</option>
              {suppliers.map((s) => (
                <option key={s.supplier_id} value={s.supplier_id}>{s.name}</option>
              ))}
            </select>
          </div>
          <div className="grid grid-2">
            <div className="form-row">
              <label>Batch No</label>
              <input
                placeholder="e.g. B2027-01"
                value={form.batch_no}
                onChange={(e) => setForm({ ...form, batch_no: e.target.value })}
                required
              />
            </div>
            <div className="form-row">
              <label>Quantity</label>
              <input
                type="number"
                min="1"
                value={form.quantity}
                onChange={(e) => setForm({ ...form, quantity: e.target.value })}
                required
              />
            </div>
          </div>
          <div className="grid grid-2">
            <div className="form-row">
              <label>Expiry Date</label>
              <input
                type="date"
                value={form.expiry_date}
                onChange={(e) => setForm({ ...form, expiry_date: e.target.value })}
                required
              />
            </div>
            <div className="form-row">
              <label>Unit Cost (₹, optional)</label>
              <input
                type="number"
                step="0.01"
                min="0"
                placeholder="Uses default cost price"
                value={form.unit_cost}
                onChange={(e) => setForm({ ...form, unit_cost: e.target.value })}
              />
            </div>
          </div>
          <button className="btn btn-primary btn-lg" style={{ width: "100%" }}>
            Save Stock-In Batch
          </button>
        </form>
      </div>

      <div className="card">
        <h3>Recent Stock-In Purchases</h3>
        {purchases.length === 0 ? (
          <div className="kpi-sub">No recent purchases to show.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Medicine</th>
                <th>Batch</th>
                <th>Qty</th>
                <th>Expiry</th>
              </tr>
            </thead>
            <tbody>
              {purchases.map((p) => (
                <tr key={p.purchase_id}>
                  <td>{p.purchase_date}</td>
                  <td>{p.medicine_name}</td>
                  <td>{p.batch_no}</td>
                  <td>{p.quantity}</td>
                  <td>{p.expiry_date}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
