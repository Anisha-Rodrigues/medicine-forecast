import React, { useEffect, useMemo, useState } from "react";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
  Filler,
} from "chart.js";
import { Line } from "react-chartjs-2";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { MOCK_MEDICINES } from "../mock/mockData";

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Title, Tooltip, Legend, Filler);

export default function ForecastPage() {
  const { isMock } = useAuth();
  const [medicines, setMedicines] = useState([]);
  const [selectedMed, setSelectedMed] = useState("1");
  const [horizon, setHorizon] = useState(30);
  const [forecastData, setForecastData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const loadMedicines = async () => {
    if (isMock) {
      setMedicines(MOCK_MEDICINES);
      return;
    }
    const res = await api.get("/medicines");
    setMedicines(res.data);
  };

  const loadForecasts = async (medId, h) => {
    setLoading(true);
    setError("");
    if (isMock) {
      const today = new Date();
      const daily = [];
      const recent_actuals = [];
      for (let i = -14; i < h; i++) {
        const d = new Date(today);
        d.setDate(d.getDate() + i);
        const ds = d.toISOString().slice(0, 10);
        if (i < 0) {
          recent_actuals.push({ date: ds, units_sold: 4 + (Math.abs(i) % 4) });
        }
        if (i >= -7) {
          const pred = 5.2 + Math.sin(i) * 1.1;
          daily.push({
            forecast_date: ds,
            predicted_units: Number(pred.toFixed(2)),
            lower: Number(Math.max(0, pred - 2.1).toFixed(2)),
            upper: Number((pred + 2.1).toFixed(2)),
            actual_units: i < 0 ? 4 + (Math.abs(i) % 4) : null,
            model_name: "sba",
            model_version: "v20261204-163153",
          });
        }
      }
      setForecastData({
        horizon_days: h,
        summary: [
          {
            medicine_id: Number(medId),
            horizon_days: h,
            predicted_units: Number((h * 5.2).toFixed(1)),
            lower: Number((h * 3.1).toFixed(1)),
            upper: Number((h * 7.3).toFixed(1)),
            model_name: "sba",
            model_version: "v20261204-163153",
          },
        ],
        daily,
        recent_actuals,
      });
      setLoading(false);
      return;
    }

    try {
      const res = await api.get(`/forecasts?medicine_id=${medId}&horizon_days=${h}&include_history_days=14`);
      setForecastData(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load forecasts");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMedicines().catch(() => {});
  }, [isMock]);

  useEffect(() => {
    loadForecasts(selectedMed, horizon);
  }, [isMock, selectedMed, horizon]);

  const handleRunForecast = async () => {
    if (isMock) {
      setMsg("Forecasts refreshed [Mock].");
      return;
    }
    setRunning(true);
    setMsg("");
    setError("");
    try {
      const res = await api.post(`/forecasts/run?horizon_days=${horizon}`);
      setMsg(`Stored ${res.data.forecast_rows_stored} forecast rows & updated ${res.data.recommendations_updated} recommendations.`);
      await loadForecasts(selectedMed, horizon);
    } catch (err) {
      setError(err.response?.data?.detail || "Forecast run failed");
    } finally {
      setRunning(false);
    }
  };

  const chartData = useMemo(() => {
    if (!forecastData) return null;
    const actualMap = new Map((forecastData.recent_actuals || []).map((a) => [a.date, a.units_sold]));
    const predMap = new Map((forecastData.daily || []).map((d) => [d.forecast_date, d]));
    const allDates = Array.from(new Set([...actualMap.keys(), ...predMap.keys()])).sort();

    return {
      labels: allDates,
      datasets: [
        {
          label: "Actual Units Sold",
          data: allDates.map((dt) => {
            const p = predMap.get(dt);
            return actualMap.has(dt) ? actualMap.get(dt) : p?.actual_units ?? null;
          }),
          borderColor: "#0f172a",
          backgroundColor: "#0f172a",
          tension: 0.25,
        },
        {
          label: "Predicted Demand",
          data: allDates.map((dt) => predMap.get(dt)?.predicted_units ?? null),
          borderColor: "#0f766e",
          backgroundColor: "#0f766e",
          borderDash: [5, 4],
          tension: 0.25,
        },
        {
          label: "Upper (80% range)",
          data: allDates.map((dt) => predMap.get(dt)?.upper ?? null),
          borderColor: "rgba(15, 118, 110, 0.25)",
          backgroundColor: "rgba(15, 118, 110, 0.10)",
          fill: "+1",
          pointRadius: 0,
        },
        {
          label: "Lower (80% range)",
          data: allDates.map((dt) => predMap.get(dt)?.lower ?? null),
          borderColor: "rgba(15, 118, 110, 0.25)",
          pointRadius: 0,
        },
      ],
    };
  }, [forecastData]);

  const summary = forecastData?.summary?.[0];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", flexWrap: "wrap", gap: 14 }}>
          <div style={{ display: "flex", gap: 14, flexWrap: "wrap", flex: 1 }}>
            <div style={{ minWidth: 260, flex: 1 }}>
              <label>Medicine</label>
              <select value={selectedMed} onChange={(e) => setSelectedMed(e.target.value)}>
                {medicines.map((m) => (
                  <option key={m.medicine_id} value={m.medicine_id}>
                    {m.name} ({m.atc_code || m.category})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label>Forecast Horizon</label>
              <div style={{ display: "flex", gap: 8 }}>
                <button
                  type="button"
                  className={`btn ${horizon === 7 ? "btn-primary" : "btn-secondary"}`}
                  onClick={() => setHorizon(7)}
                >
                  7 Days
                </button>
                <button
                  type="button"
                  className={`btn ${horizon === 30 ? "btn-primary" : "btn-secondary"}`}
                  onClick={() => setHorizon(30)}
                >
                  30 Days
                </button>
              </div>
            </div>
          </div>
          <button className="btn btn-primary" onClick={handleRunForecast} disabled={running}>
            {running ? "Running ML Model..." : "Re-run ML Forecasts"}
          </button>
        </div>
      </div>

      {msg && <div className="alert alert-success">{msg}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      {summary && (
        <div className="grid grid-3">
          <div className="card">
            <div className="kpi-label">{horizon}-Day Predicted Demand</div>
            <div className="kpi-value">{summary.predicted_units} units</div>
            <div className="kpi-sub">80% range: {summary.lower} – {summary.upper}</div>
          </div>
          <div className="card">
            <div className="kpi-label">Selected Champion Model</div>
            <div className="kpi-value" style={{ textTransform: "uppercase" }}>{summary.model_name}</div>
            <div className="kpi-sub">Version: {summary.model_version}</div>
          </div>
          <div className="card">
            <div className="kpi-label">Avg Daily Forecast</div>
            <div className="kpi-value">{(summary.predicted_units / Math.max(1, summary.horizon_days)).toFixed(2)}</div>
            <div className="kpi-sub">units / day</div>
          </div>
        </div>
      )}

      <div className="card">
        <h3>Actual vs Predicted Demand</h3>
        {loading || !chartData ? (
          <div>Loading forecast chart...</div>
        ) : (
          <div style={{ height: 340 }}>
            <Line
              data={chartData}
              options={{
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                scales: { y: { beginAtZero: true } },
              }}
            />
          </div>
        )}
      </div>
    </div>
  );
}
