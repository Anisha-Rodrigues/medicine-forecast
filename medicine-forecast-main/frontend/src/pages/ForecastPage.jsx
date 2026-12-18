import React, { useEffect, useMemo, useState } from "react";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Title,
  Tooltip,
  Legend,
  Filler,
} from "chart.js";
import { Bar, Line } from "react-chartjs-2";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { MOCK_MEDICINES, MOCK_METRICS } from "../mock/mockData";

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Title,
  Tooltip,
  Legend,
  Filler
);

const MODEL_DESCRIPTIONS = {
  sba: "Syntetos-Boylan Approximation (bias-corrected Croston)",
  croston: "Croston's Intermittent Demand Method",
  ma28: "28-Day Moving Average",
  snaive: "Seasonal Naive (same weekday, last 4 weeks)",
  ridge: "Ridge Linear Regression (lag + rolling + calendar features)",
  rf: "Random Forest Regressor (non-linear tree ensemble)",
  xgb: "XGBoost Gradient Boosted Trees",
  lstm: "PyTorch LSTM Sequence Model",
  hybrid: "LSTM + XGBoost Inverse-RMSE Blend",
  ma28_fallback: "Fallback 28-Day Average (< 120 days history)",
};

const COMPARE_COLORS = {
  sba: "#0f766e",
  croston: "#2563eb",
  ma28: "#d97706",
  snaive: "#7c3aed",
  ridge: "#dc2626",
  rf: "#059669",
  xgb: "#db2777",
};

export default function ForecastPage() {
  const { isMock } = useAuth();
  const [medicines, setMedicines] = useState([]);
  const [selectedModel, setSelectedModel] = useState("ALL");
  const [selectedMed, setSelectedMed] = useState("1");
  const [horizon, setHorizon] = useState(30);
  const [forecastData, setForecastData] = useState(null);
  const [allAssignments, setAllAssignments] = useState({});
  const [availableModels, setAvailableModels] = useState([]);
  const [compareData, setCompareData] = useState(null);
  const [showCompareOverlay, setShowCompareOverlay] = useState(false);
  const [metricsData, setMetricsData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const loadMedicinesAndMetrics = async () => {
    if (isMock) {
      setMedicines(MOCK_MEDICINES);
      setMetricsData(MOCK_METRICS);
      return;
    }
    const [mRes, perfRes] = await Promise.all([api.get("/medicines"), api.get("/model-metrics")]);
    setMedicines(mRes.data);
    setMetricsData(perfRes.data);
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
            model_version: "mock",
          });
        }
      }
      const mockAssign = {
        sba: MOCK_MEDICINES.slice(0, 4).map((m) => ({
          medicine_id: m.medicine_id,
          medicine_name: m.name,
          category: m.category,
          atc_code: m.atc_code,
          predicted_units: Number((h * 5.2).toFixed(1)),
          history_days: 365,
          model_name: "sba",
        })),
        croston: MOCK_MEDICINES.slice(4, 5).map((m) => ({
          medicine_id: m.medicine_id,
          medicine_name: m.name,
          category: m.category,
          atc_code: m.atc_code,
          predicted_units: Number((h * 2.1).toFixed(1)),
          history_days: 180,
          model_name: "croston",
        })),
        ma28: MOCK_MEDICINES.slice(5).map((m) => ({
          medicine_id: m.medicine_id,
          medicine_name: m.name,
          category: m.category,
          atc_code: m.atc_code,
          predicted_units: Number((h * 3.4).toFixed(1)),
          history_days: 180,
          model_name: "ma28",
        })),
      };
      setAvailableModels(["sba", "croston", "ma28", "snaive", "ridge", "rf", "ma28_fallback"]);
      setAllAssignments(mockAssign);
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
            model_version: "mock",
            history_days: 365,
          },
        ],
        daily,
        recent_actuals,
      });
      setLoading(false);
      return;
    }

    try {
      const [fcRes, cmpRes] = await Promise.all([
        api.get(`/forecasts?medicine_id=${medId}&horizon_days=${h}&include_history_days=14`),
        api.get(`/forecasts/compare?medicine_id=${medId}&horizon_days=${h}`),
      ]);
      setForecastData(fcRes.data);
      setAvailableModels(fcRes.data.available_models || []);
      setAllAssignments(fcRes.data.model_assignments || {});
      setCompareData(cmpRes.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load forecasts");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMedicinesAndMetrics().catch((err) =>
      setError(err.response?.data?.detail || "Failed to load model metrics")
    );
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
      setMsg(
        `Stored ${res.data.forecast_rows_stored} forecast rows & updated ${res.data.recommendations_updated} recommendations.`
      );
      await loadForecasts(selectedMed, horizon);
    } catch (err) {
      setError(err.response?.data?.detail || "Forecast run failed");
    } finally {
      setRunning(false);
    }
  };

  const displayedMedicines = useMemo(() => {
    if (selectedModel === "ALL") {
      return Object.values(allAssignments).flat().sort((a, b) => a.medicine_id - b.medicine_id);
    }
    return allAssignments[selectedModel] || [];
  }, [allAssignments, selectedModel]);

  const handleSelectModel = (modelName) => {
    setSelectedModel(modelName);
    const list =
      modelName === "ALL"
        ? Object.values(allAssignments).flat().sort((a, b) => a.medicine_id - b.medicine_id)
        : allAssignments[modelName] || [];
    if (list.length > 0 && !list.some((m) => String(m.medicine_id) === String(selectedMed))) {
      setSelectedMed(String(list[0].medicine_id));
    }
  };

  const chartData = useMemo(() => {
    if (!forecastData) return null;
    const actualMap = new Map((forecastData.recent_actuals || []).map((a) => [a.date, a.units_sold]));
    const predMap = new Map((forecastData.daily || []).map((d) => [d.forecast_date, d]));
    const compareDates = new Set();
    if (showCompareOverlay && compareData?.models) {
      Object.values(compareData.models).forEach((arr) =>
        arr.forEach((pt) => compareDates.add(pt.forecast_date))
      );
    }
    const allDates = Array.from(new Set([...actualMap.keys(), ...predMap.keys(), ...compareDates])).sort();

    const datasets = [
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
        label: `Assigned Model (${(forecastData?.summary?.[0]?.model_name || "champion").toUpperCase()})`,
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
    ];

    if (showCompareOverlay && compareData?.models) {
      Object.entries(compareData.models).forEach(([mname, series]) => {
        const mMap = new Map(series.map((s) => [s.forecast_date, s.predicted_units]));
        datasets.push({
          label: `${mname.toUpperCase()} Forecast`,
          data: allDates.map((dt) => mMap.get(dt) ?? null),
          borderColor: COMPARE_COLORS[mname] || "#64748b",
          borderWidth: 1.5,
          pointRadius: 0,
          tension: 0.2,
        });
      });
    }

    return { labels: allDates, datasets };
  }, [forecastData, compareData, showCompareOverlay]);

  const summary = forecastData?.summary?.[0];
  const valRows = metricsData?.metrics?.filter((m) => m.split === "validation") || [];
  const testRows = metricsData?.metrics?.filter((m) => m.split === "test") || [];
  const perfBarData = {
    labels: valRows.map((r) => r.model.toUpperCase()),
    datasets: [
      { label: "Validation 7-day WAPE", data: valRows.map((r) => r.wape_7d), backgroundColor: "#0f766e" },
      {
        label: "Test 7-day WAPE",
        data: valRows.map((r) => testRows.find((t) => t.model === r.model)?.wape_7d ?? 0),
        backgroundColor: "#64748b",
      },
    ],
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      {/* Header & Controls */}
      <div className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", flexWrap: "wrap", gap: 14 }}>
          <div style={{ display: "flex", gap: 14, flexWrap: "wrap", flex: 1 }}>
            <div style={{ minWidth: 260, flex: 1 }}>
              <label>Selected Medicine</label>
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
          <div style={{ display: "flex", gap: 8 }}>
            <button
              type="button"
              className={`btn ${showCompareOverlay ? "btn-primary" : "btn-secondary"}`}
              onClick={() => setShowCompareOverlay((v) => !v)}
            >
              {showCompareOverlay ? "Hide Model Comparison Curves" : "Compare All Models on Graph"}
            </button>
            <button className="btn btn-primary" onClick={handleRunForecast} disabled={running}>
              {running ? "Running ML Model..." : "Re-run ML Forecasts"}
            </button>
          </div>
        </div>
      </div>

      {msg && <div className="alert alert-success">{msg}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      {/* Model-Wise Medicine Visualization */}
      <div className="card">
        <h3 style={{ marginBottom: 6 }}>Model-Wise Medicine Visualization</h3>
        <div className="kpi-sub" style={{ marginBottom: 12 }}>
          Click any forecasting model to inspect only the medicines assigned to it, then click a medicine to plot its historical sales &amp; forecast.
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14 }}>
          <button
            type="button"
            className={`btn ${selectedModel === "ALL" ? "btn-primary" : "btn-secondary"}`}
            onClick={() => handleSelectModel("ALL")}
          >
            All Models ({Object.values(allAssignments).reduce((acc, arr) => acc + arr.length, 0)})
          </button>
          {availableModels.map((mname) => {
            const count = (allAssignments[mname] || []).length;
            return (
              <button
                key={mname}
                type="button"
                className={`btn ${selectedModel === mname ? "btn-primary" : "btn-secondary"}`}
                onClick={() => handleSelectModel(mname)}
                title={MODEL_DESCRIPTIONS[mname] || mname}
              >
                {mname.toUpperCase()} ({count})
              </button>
            );
          })}
        </div>

        {selectedModel !== "ALL" && (
          <div className="alert alert-info" style={{ marginBottom: 12 }}>
            <strong>{selectedModel.toUpperCase()}</strong>: {MODEL_DESCRIPTIONS[selectedModel] || "Forecasting model"} —{" "}
            {displayedMedicines.length} medicine(s) assigned.
          </div>
        )}

        {displayedMedicines.length === 0 ? (
          <div className="kpi-sub">No medicines are currently assigned to {selectedModel.toUpperCase()}.</div>
        ) : (
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {displayedMedicines.map((item) => {
              const active = String(item.medicine_id) === String(selectedMed);
              return (
                <button
                  key={item.medicine_id}
                  type="button"
                  onClick={() => setSelectedMed(String(item.medicine_id))}
                  className={`btn ${active ? "btn-primary" : "btn-secondary"}`}
                  style={{ fontSize: 13, padding: "8px 12px" }}
                >
                  <span>{item.medicine_name}</span>
                  <span className="badge" style={{ background: "rgba(255,255,255,0.22)", color: "inherit" }}>
                    {item.model_name.toUpperCase()} • {item.predicted_units}u
                  </span>
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* Selected Medicine Forecast Summary & Chart */}
      {summary && (
        <>
          {summary.model_name === "ma28_fallback" && (
            <div className="alert alert-info" style={{ marginBottom: 0 }}>
              Insufficient sales history ({summary.history_days ?? 0} days &lt; 120-day minimum) — using safe{" "}
              <strong>MA28_FALLBACK</strong> baseline.
            </div>
          )}
          <div className="grid grid-3">
            <div className="card">
              <div className="kpi-label">{horizon}-Day Predicted Demand</div>
              <div className="kpi-value">{summary.predicted_units} units</div>
              <div className="kpi-sub">80% range: {summary.lower} – {summary.upper}</div>
            </div>
            <div className="card">
              <div className="kpi-label">Assigned Model</div>
              <div className="kpi-value" style={{ textTransform: "uppercase" }}>{summary.model_name}</div>
              <div className="kpi-sub">
                Version: {summary.model_version} • History: {summary.history_days ?? "-"} days
              </div>
            </div>
            <div className="card">
              <div className="kpi-label">Avg Daily Forecast</div>
              <div className="kpi-value">
                {(summary.predicted_units / Math.max(1, summary.horizon_days)).toFixed(2)}
              </div>
              <div className="kpi-sub">units / day</div>
            </div>
          </div>
        </>
      )}

      <div className="card">
        <h3>Actual vs Predicted Demand ({summary?.medicine_name || `Medicine #${selectedMed}`})</h3>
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

      {/* Per-Medicine Cross-Model Totals */}
      {compareData?.totals && Object.keys(compareData.totals).length > 0 && (
        <div className="card">
          <h3>{horizon}-Day Forecast Comparison for {compareData.medicine_name}</h3>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            {Object.entries(compareData.totals).map(([mname, tot]) => (
              <div
                key={mname}
                style={{
                  border: "1px solid var(--border)",
                  borderRadius: 8,
                  padding: "10px 14px",
                  minWidth: 130,
                  background: summary?.model_name === mname ? "var(--primary-soft)" : "var(--surface-alt)",
                }}
              >
                <div className="kpi-label">{mname.toUpperCase()}</div>
                <div style={{ fontSize: 20, fontWeight: 700 }}>{tot} u</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Merged Model Performance & Model Card Section */}
      {metricsData && (
        <>
          <div className="card">
            <h2 style={{ marginBottom: 6 }}>ML Model Performance &amp; Model Card</h2>
            <div className="kpi-sub">
              Version: <strong>{metricsData.model_card?.model_version}</strong> • Trained through:{" "}
              <strong>{metricsData.model_card?.trained_through}</strong> • Data source:{" "}
              <strong>{metricsData.model_card?.data_source || "pharmacy:salesdaily.csv"}</strong>
            </div>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 12 }}>
              {Object.entries(metricsData.model_card?.champion_per_class || {}).map(([cls, mod]) => (
                <span key={cls} className="badge badge-ok">
                  {cls}: {String(mod).toUpperCase()}
                </span>
              ))}
            </div>
          </div>

          <div className="card">
            <h3>7-Day WAPE Comparison Across Models (Lower is Better)</h3>
            <div style={{ height: 280 }}>
              <Bar data={perfBarData} options={{ responsive: true, maintainAspectRatio: false }} />
            </div>
          </div>

          <div className="card">
            <h3>Detailed Validation &amp; Test Metrics</h3>
            <table>
              <thead>
                <tr>
                  <th>Split</th>
                  <th>Model</th>
                  <th>MAE</th>
                  <th>RMSE</th>
                  <th>WAPE (Daily)</th>
                  <th>WAPE (7-Day)</th>
                  <th>Bias</th>
                </tr>
              </thead>
              <tbody>
                {metricsData.metrics.map((m, idx) => (
                  <tr key={`${m.split}-${m.model}-${idx}`}>
                    <td>{m.split}</td>
                    <td><strong>{m.model.toUpperCase()}</strong></td>
                    <td>{m.mae}</td>
                    <td>{m.rmse}</td>
                    <td>{m.wape}</td>
                    <td><strong>{m.wape_7d}</strong></td>
                    <td>{m.bias}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
