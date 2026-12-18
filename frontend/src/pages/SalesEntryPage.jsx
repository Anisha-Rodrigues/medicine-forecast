import React, { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { MOCK_MEDICINES } from "../mock/mockData";

export default function SalesEntryPage() {
  const { isMock } = useAuth();
  const [medicines, setMedicines] = useState([]);
  const [search, setSearch] = useState("");
  const [selectedMed, setSelectedMed] = useState(null);
  const [quantity, setQuantity] = useState(1);
  const [recentSales, setRecentSales] = useState([]);
  const [statusMsg, setStatusMsg] = useState(null);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const searchRef = useRef(null);
  const qtyRef = useRef(null);

  const loadData = async () => {
    if (isMock) {
      setMedicines(MOCK_MEDICINES);
      return;
    }
    const [mRes, sRes] = await Promise.all([api.get("/medicines"), api.get("/sales?limit=10")]);
    setMedicines(mRes.data);
    setRecentSales(sRes.data);
  };

  useEffect(() => {
    loadData().catch(() => setError("Failed to load medicines for sale entry"));
    searchRef.current?.focus();
  }, [isMock]);

  const matches = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return medicines.slice(0, 8);
    return medicines
      .filter(
        (m) =>
          m.name.toLowerCase().includes(q) ||
          (m.atc_code || "").toLowerCase().includes(q) ||
          m.category.toLowerCase().includes(q)
      )
      .slice(0, 8);
  }, [medicines, search]);

  const pickMedicine = (med) => {
    setSelectedMed(med);
    setSearch(med.name);
    setError("");
    setTimeout(() => qtyRef.current?.focus(), 0);
  };

  const handleSale = async (e) => {
    e.preventDefault();
    if (!selectedMed) {
      setError("Please select a medicine first.");
      return;
    }
    setError("");
    setStatusMsg(null);
    setSubmitting(true);
    try {
      if (isMock) {
        const msg = `Sale saved. ${quantity} units taken from earliest-expiry batch (Mock FEFO).`;
        setStatusMsg(msg);
        setRecentSales((prev) => [
          {
            sale_id: Date.now(),
            medicine_name: selectedMed.name,
            units_sold: Number(quantity),
            total_amount: Number(quantity) * selectedMed.selling_price,
            date: new Date().toISOString().slice(0, 10),
            allocations: [{ batch_no: "B0001", take: Number(quantity) }],
          },
          ...prev,
        ]);
      } else {
        const res = await api.post("/sales", {
          medicine_id: selectedMed.medicine_id,
          quantity: Number(quantity),
        });
        setStatusMsg(res.data.message);
        window.dispatchEvent(new Event("inventory-changed"));
        await loadData();
      }
      setSearch("");
      setSelectedMed(null);
      setQuantity(1);
      searchRef.current?.focus();
    } catch (err) {
      setError(err.response?.data?.detail || "Sale failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid grid-2">
      <div className="card">
        <h2>Fast Counter Sale (FEFO)</h2>
        <p className="kpi-sub" style={{ marginBottom: 16 }}>
          Type medicine name or ATC code, press Tab/Enter to set quantity, and save. Expired batches are automatically skipped.
        </p>

        {statusMsg && <div className="alert alert-success">{statusMsg}</div>}
        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSale}>
          <div className="form-row">
            <label htmlFor="med-search">Search Medicine</label>
            <input
              ref={searchRef}
              id="med-search"
              placeholder="Start typing medicine name or ATC (e.g., N02BE, Paracetamol)..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setSelectedMed(null);
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !selectedMed && matches.length > 0) {
                  e.preventDefault();
                  pickMedicine(matches[0]);
                }
              }}
            />
            {!selectedMed && matches.length > 0 && (
              <div style={{ border: "1px solid var(--border)", borderRadius: 8, marginTop: 6, overflow: "hidden" }}>
                {matches.map((m) => (
                  <button
                    key={m.medicine_id}
                    type="button"
                    onClick={() => pickMedicine(m)}
                    style={{
                      width: "100%",
                      textAlign: "left",
                      padding: "10px 12px",
                      border: "none",
                      borderBottom: "1px solid var(--border)",
                      background: "#fff",
                      cursor: "pointer",
                      display: "flex",
                      justifyContent: "space-between",
                    }}
                  >
                    <span><strong>{m.name}</strong> ({m.atc_code || m.category})</span>
                    <span className="kpi-sub">Stock: {m.total_unexpired_stock ?? "-"} • ₹{m.selling_price}</span>
                  </button>
                ))}
              </div>
            )}
          </div>

          {selectedMed && (
            <div className="alert alert-info">
              Selected: <strong>{selectedMed.name}</strong> — Unexpired stock: <strong>{selectedMed.total_unexpired_stock}</strong> {selectedMed.unit}s @ ₹{selectedMed.selling_price}
            </div>
          )}

          <div className="form-row">
            <label htmlFor="sale-qty">Quantity</label>
            <input
              ref={qtyRef}
              id="sale-qty"
              type="number"
              min="1"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              required
            />
          </div>

          <button className="btn btn-primary btn-lg" style={{ width: "100%" }} disabled={submitting}>
            {submitting ? "Saving..." : "Complete Sale (FEFO Deduct)"}
          </button>
        </form>
      </div>

      <div className="card">
        <h3>Recent Counter Sales</h3>
        {recentSales.length === 0 ? (
          <div className="kpi-sub">No recent interactive sales recorded yet.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Medicine</th>
                <th>Qty</th>
                <th>Batches Used</th>
              </tr>
            </thead>
            <tbody>
              {recentSales.map((s) => (
                <tr key={s.sale_id}>
                  <td>{s.date}</td>
                  <td>{s.medicine_name}</td>
                  <td>{s.units_sold}</td>
                  <td>
                    {s.allocations?.length
                      ? s.allocations.map((a) => `${a.batch_no} (${a.take})`).join(", ")
                      : "Historical"}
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
