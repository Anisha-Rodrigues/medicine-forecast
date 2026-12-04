import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { MOCK_MEDICINES, MOCK_SUPPLIERS } from "../mock/mockData";

export default function MedicinesPage() {
  const { isMock } = useAuth();
  const [medicines, setMedicines] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [search, setSearch] = useState("");
  const [form, setForm] = useState({
    name: "",
    category: "analgesic",
    atc_code: "",
    unit: "strip",
    lead_time_days: 3,
    shelf_life_days: 730,
    cost_price: 40,
    selling_price: 65,
  });
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    if (isMock) {
      setMedicines(MOCK_MEDICINES);
      setSuppliers(MOCK_SUPPLIERS);
      return;
    }
    const [mRes, sRes] = await Promise.all([api.get("/medicines"), api.get("/suppliers")]);
    setMedicines(mRes.data);
    setSuppliers(sRes.data);
  };

  useEffect(() => {
    load().catch(() => setError("Failed to load medicines"));
  }, [isMock]);

  const handleCreate = async (e) => {
    e.preventDefault();
    setError("");
    setMsg("");
    try {
      if (isMock) {
        setMedicines((prev) => [
          ...prev,
          { ...form, medicine_id: Date.now(), cold_chain: 0, total_unexpired_stock: 0 },
        ]);
        setMsg(`Medicine "${form.name}" added [Mock].`);
      } else {
        await api.post("/medicines", {
          ...form,
          lead_time_days: Number(form.lead_time_days),
          shelf_life_days: Number(form.shelf_life_days),
          cost_price: Number(form.cost_price),
          selling_price: Number(form.selling_price),
        });
        setMsg(`Medicine "${form.name}" added.`);
        await load();
      }
      setForm({ ...form, name: "", atc_code: "" });
    } catch (err) {
      setError(err.response?.data?.detail || "Could not create medicine");
    }
  };

  const filtered = medicines.filter((m) =>
    m.name.toLowerCase().includes(search.toLowerCase()) ||
    (m.atc_code || "").toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <div className="grid grid-2">
        <div className="card">
          <h2>Add New Medicine</h2>
          {msg && <div className="alert alert-success">{msg}</div>}
          {error && <div className="alert alert-error">{error}</div>}
          <form onSubmit={handleCreate}>
            <div className="form-row">
              <label>Medicine Name</label>
              <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            </div>
            <div className="grid grid-2">
              <div className="form-row">
                <label>Category</label>
                <input value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} required />
              </div>
              <div className="form-row">
                <label>ATC Code</label>
                <input value={form.atc_code} onChange={(e) => setForm({ ...form, atc_code: e.target.value })} />
              </div>
            </div>
            <div className="grid grid-2">
              <div className="form-row">
                <label>Lead Time (days)</label>
                <input type="number" min="1" value={form.lead_time_days} onChange={(e) => setForm({ ...form, lead_time_days: e.target.value })} />
              </div>
              <div className="form-row">
                <label>Shelf Life (days)</label>
                <input type="number" min="30" value={form.shelf_life_days} onChange={(e) => setForm({ ...form, shelf_life_days: e.target.value })} />
              </div>
            </div>
            <div className="grid grid-2">
              <div className="form-row">
                <label>Cost Price (₹)</label>
                <input type="number" step="0.01" value={form.cost_price} onChange={(e) => setForm({ ...form, cost_price: e.target.value })} />
              </div>
              <div className="form-row">
                <label>Selling Price (₹)</label>
                <input type="number" step="0.01" value={form.selling_price} onChange={(e) => setForm({ ...form, selling_price: e.target.value })} />
              </div>
            </div>
            <button className="btn btn-primary">Create Medicine</button>
          </form>
        </div>

        <div className="card">
          <h3>Suppliers ({suppliers.length})</h3>
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Contact</th>
                <th>Lead Time</th>
              </tr>
            </thead>
            <tbody>
              {suppliers.map((s) => (
                <tr key={s.supplier_id}>
                  <td><strong>{s.name}</strong><div className="kpi-sub">{s.email}</div></td>
                  <td>{s.contact_person}<div className="kpi-sub">{s.phone}</div></td>
                  <td>{s.lead_time_days} days</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, marginBottom: 12 }}>
          <h3 style={{ margin: 0 }}>Medicines Catalogue ({filtered.length})</h3>
          <input
            style={{ maxWidth: 300 }}
            placeholder="Search medicines..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Name</th>
              <th>Category / ATC</th>
              <th>Lead / Shelf</th>
              <th>Cost / Sell (₹)</th>
              <th>Unexpired Stock</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((m) => (
              <tr key={m.medicine_id}>
                <td>{m.medicine_id}</td>
                <td><strong>{m.name}</strong></td>
                <td>{m.category} {m.atc_code ? `(${m.atc_code})` : ""}</td>
                <td>{m.lead_time_days}d / {m.shelf_life_days}d</td>
                <td>₹{m.cost_price} / ₹{m.selling_price}</td>
                <td><strong>{m.total_unexpired_stock ?? "-"}</strong></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
