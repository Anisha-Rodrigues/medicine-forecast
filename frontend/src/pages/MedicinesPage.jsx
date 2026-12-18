import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { MOCK_MEDICINES, MOCK_SUPPLIERS } from "../mock/mockData";

export default function MedicinesPage() {
  const { isMock } = useAuth();
  const [medicines, setMedicines] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [search, setSearch] = useState("");
  const [medForm, setMedForm] = useState({
    name: "",
    category: "analgesic",
    atc_code: "",
    unit: "strip",
    lead_time_days: 3,
    shelf_life_days: 730,
    cold_chain: 0,
    return_eligible: true,
    cost_price: 40,
    selling_price: 65,
    supplier_id: "",
  });
  const [supForm, setSupForm] = useState({
    name: "",
    contact_person: "",
    phone: "",
    email: "",
    address: "",
    lead_time_days: 2,
    accepts_expired_returns: true,
    return_window_days: 30,
  });
  const [editingSupId, setEditingSupId] = useState(null);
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
    load().catch(() => setError("Failed to load medicines and suppliers"));
  }, [isMock]);

  const handleCreateMedicine = async (e) => {
    e.preventDefault();
    setError("");
    setMsg("");
    try {
      const payload = {
        ...medForm,
        lead_time_days: Number(medForm.lead_time_days),
        shelf_life_days: Number(medForm.shelf_life_days),
        cold_chain: Number(medForm.cold_chain),
        return_eligible: Boolean(medForm.return_eligible),
        cost_price: Number(medForm.cost_price),
        selling_price: Number(medForm.selling_price),
        supplier_id: medForm.supplier_id ? Number(medForm.supplier_id) : null,
      };
      if (isMock) {
        setMedicines((prev) => [
          ...prev,
          { ...payload, medicine_id: Date.now(), total_unexpired_stock: 0 },
        ]);
        setMsg(`Medicine "${medForm.name}" added [Mock].`);
      } else {
        await api.post("/medicines", payload);
        setMsg(`Medicine "${medForm.name}" added.`);
        await load();
      }
      setMedForm((f) => ({ ...f, name: "", atc_code: "" }));
    } catch (err) {
      setError(err.response?.data?.detail || "Could not create medicine");
    }
  };

  const handleSaveSupplier = async (e) => {
    e.preventDefault();
    setError("");
    setMsg("");
    const payload = {
      name: supForm.name,
      contact_person: supForm.contact_person || null,
      phone: supForm.phone || null,
      email: supForm.email || null,
      address: supForm.address || null,
      lead_time_days: Number(supForm.lead_time_days),
      accepts_expired_returns: Boolean(supForm.accepts_expired_returns),
      return_window_days: Number(supForm.return_window_days),
    };
    try {
      if (isMock) {
        if (editingSupId) {
          setSuppliers((prev) => prev.map((s) => (s.supplier_id === editingSupId ? { ...s, ...payload } : s)));
          setMsg(`Supplier "${supForm.name}" updated [Mock].`);
        } else {
          setSuppliers((prev) => [...prev, { ...payload, supplier_id: Date.now() }]);
          setMsg(`Supplier "${supForm.name}" added [Mock].`);
        }
      } else if (editingSupId) {
        await api.put(`/suppliers/${editingSupId}`, payload);
        setMsg(`Supplier "${supForm.name}" updated.`);
        await load();
      } else {
        await api.post("/suppliers", payload);
        setMsg(`Supplier "${supForm.name}" added.`);
        await load();
      }
      setEditingSupId(null);
      setSupForm({
        name: "",
        contact_person: "",
        phone: "",
        email: "",
        address: "",
        lead_time_days: 2,
        accepts_expired_returns: true,
        return_window_days: 30,
      });
    } catch (err) {
      setError(err.response?.data?.detail || "Could not save supplier");
    }
  };

  const startEditSupplier = (s) => {
    setEditingSupId(s.supplier_id);
    setSupForm({
      name: s.name || "",
      contact_person: s.contact_person || "",
      phone: s.phone || "",
      email: s.email || "",
      address: s.address || "",
      lead_time_days: s.lead_time_days ?? 2,
      accepts_expired_returns: s.accepts_expired_returns ?? true,
      return_window_days: s.return_window_days ?? 30,
    });
  };

  const handleDeleteMedicine = async (med) => {
    setError("");
    setMsg("");
    try {
      if (isMock) {
        setMedicines((prev) => prev.filter((m) => m.medicine_id !== med.medicine_id));
        setMsg(`Deleted "${med.name}" [Mock].`);
        return;
      }
      await api.delete(`/medicines/${med.medicine_id}`);
      setMsg(`Deleted "${med.name}".`);
      await load();
    } catch (err) {
      setError(err.response?.data?.detail || "Could not delete medicine");
    }
  };

  const supMap = new Map(suppliers.map((s) => [s.supplier_id, s]));
  const filtered = medicines.filter(
    (m) =>
      m.name.toLowerCase().includes(search.toLowerCase()) ||
      (m.atc_code || "").toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      {msg && <div className="alert alert-success">{msg}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      <div className="grid grid-2">
        <div className="card">
          <h2>Add New Medicine</h2>
          <form onSubmit={handleCreateMedicine}>
            <div className="form-row">
              <label>Medicine Name</label>
              <input value={medForm.name} onChange={(e) => setMedForm({ ...medForm, name: e.target.value })} required />
            </div>
            <div className="grid grid-2">
              <div className="form-row">
                <label>Category</label>
                <input value={medForm.category} onChange={(e) => setMedForm({ ...medForm, category: e.target.value })} required />
              </div>
              <div className="form-row">
                <label>ATC Code</label>
                <input value={medForm.atc_code} onChange={(e) => setMedForm({ ...medForm, atc_code: e.target.value })} />
              </div>
            </div>
            <div className="form-row">
              <label>Assigned Supplier</label>
              <select value={medForm.supplier_id} onChange={(e) => setMedForm({ ...medForm, supplier_id: e.target.value })}>
                <option value="">No supplier assigned</option>
                {suppliers.map((s) => (
                  <option key={s.supplier_id} value={s.supplier_id}>{s.name}</option>
                ))}
              </select>
            </div>
            <div className="grid grid-2">
              <div className="form-row">
                <label>Lead Time (days)</label>
                <input type="number" min="1" value={medForm.lead_time_days} onChange={(e) => setMedForm({ ...medForm, lead_time_days: e.target.value })} />
              </div>
              <div className="form-row">
                <label>Shelf Life (days)</label>
                <input type="number" min="30" value={medForm.shelf_life_days} onChange={(e) => setMedForm({ ...medForm, shelf_life_days: e.target.value })} />
              </div>
            </div>
            <div className="grid grid-2">
              <div className="form-row">
                <label>Cost Price (₹)</label>
                <input type="number" step="0.01" value={medForm.cost_price} onChange={(e) => setMedForm({ ...medForm, cost_price: e.target.value })} />
              </div>
              <div className="form-row">
                <label>Selling Price (₹)</label>
                <input type="number" step="0.01" value={medForm.selling_price} onChange={(e) => setMedForm({ ...medForm, selling_price: e.target.value })} />
              </div>
            </div>
            <div className="form-row" style={{ display: "flex", gap: 16, alignItems: "center" }}>
              <label style={{ display: "flex", alignItems: "center", gap: 6, margin: 0 }}>
                <input
                  type="checkbox"
                  checked={Boolean(medForm.cold_chain)}
                  onChange={(e) => setMedForm({ ...medForm, cold_chain: e.target.checked ? 1 : 0 })}
                  style={{ width: "auto" }}
                />
                Cold-chain item
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 6, margin: 0 }}>
                <input
                  type="checkbox"
                  checked={Boolean(medForm.return_eligible)}
                  onChange={(e) => setMedForm({ ...medForm, return_eligible: e.target.checked })}
                  style={{ width: "auto" }}
                />
                Eligible for supplier return
              </label>
            </div>
            <button className="btn btn-primary">Create Medicine</button>
          </form>
        </div>

        <div className="card">
          <h2>{editingSupId ? "Edit Supplier" : "Add Supplier (Kankanady / Local)"}</h2>
          <form onSubmit={handleSaveSupplier}>
            <div className="form-row">
              <label>Supplier Name</label>
              <input value={supForm.name} onChange={(e) => setSupForm({ ...supForm, name: e.target.value })} required />
            </div>
            <div className="grid grid-2">
              <div className="form-row">
                <label>Phone</label>
                <input value={supForm.phone} onChange={(e) => setSupForm({ ...supForm, phone: e.target.value })} />
              </div>
              <div className="form-row">
                <label>Lead Time (days)</label>
                <input type="number" min="1" value={supForm.lead_time_days} onChange={(e) => setSupForm({ ...supForm, lead_time_days: e.target.value })} />
              </div>
            </div>
            <div className="form-row">
              <label>Address</label>
              <textarea
                rows={2}
                placeholder="e.g. Kankanady, Mangaluru, Karnataka 575002"
                value={supForm.address}
                onChange={(e) => setSupForm({ ...supForm, address: e.target.value })}
              />
            </div>
            <div className="grid grid-2">
              <div className="form-row" style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <input
                  type="checkbox"
                  checked={Boolean(supForm.accepts_expired_returns)}
                  onChange={(e) => setSupForm({ ...supForm, accepts_expired_returns: e.target.checked })}
                  style={{ width: "auto" }}
                />
                <label style={{ margin: 0 }}>Accepts post-expiry returns</label>
              </div>
              <div className="form-row">
                <label>Return Window (days post-expiry)</label>
                <input
                  type="number"
                  min="0"
                  value={supForm.return_window_days}
                  onChange={(e) => setSupForm({ ...supForm, return_window_days: e.target.value })}
                />
              </div>
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <button className="btn btn-primary">{editingSupId ? "Update Supplier" : "Add Supplier"}</button>
              {editingSupId && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => {
                    setEditingSupId(null);
                    setSupForm({
                      name: "",
                      contact_person: "",
                      phone: "",
                      email: "",
                      address: "",
                      lead_time_days: 2,
                      accepts_expired_returns: true,
                      return_window_days: 30,
                    });
                  }}
                >
                  Cancel
                </button>
              )}
            </div>
          </form>
        </div>
      </div>

      <div className="card">
        <h3>Verified Medicine Suppliers ({suppliers.length})</h3>
        <table>
          <thead>
            <tr>
              <th>Supplier</th>
              <th>Contact Phone</th>
              <th>Address</th>
              <th>Return Policy</th>
              <th>Lead Time</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {suppliers.map((s) => (
              <tr key={s.supplier_id}>
                <td><strong>{s.name}</strong></td>
                <td>{s.phone || "-"}</td>
                <td style={{ maxWidth: 320 }}>{s.address || "-"}</td>
                <td>
                  <span className={`badge ${s.accepts_expired_returns ? "badge-ok" : "badge-amber"}`}>
                    {s.accepts_expired_returns
                      ? `Post-expiry (${s.return_window_days}d window)`
                      : "Pre-expiry returns only"}
                  </span>
                </td>
                <td>{s.lead_time_days} days</td>
                <td>
                  <button type="button" className="btn btn-secondary" onClick={() => startEditSupplier(s)}>
                    Edit
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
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
              <th>Supplier</th>
              <th>Cost / Sell (₹)</th>
              <th>Unexpired Stock</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((m) => (
              <tr key={m.medicine_id}>
                <td>{m.medicine_id}</td>
                <td><strong>{m.name}</strong></td>
                <td>{m.category} {m.atc_code ? `(${m.atc_code})` : ""}</td>
                <td>{supMap.get(m.supplier_id)?.name || <span className="badge badge-amber">Unassigned</span>}</td>
                <td>₹{m.cost_price} / ₹{m.selling_price}</td>
                <td><strong>{m.total_unexpired_stock ?? "-"}</strong></td>
                <td>
                  <button type="button" className="btn btn-danger" onClick={() => handleDeleteMedicine(m)}>
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
