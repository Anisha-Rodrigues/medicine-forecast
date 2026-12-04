import React, { useEffect, useState } from "react";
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
import { MOCK_METRICS } from "../mock/mockData";

ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend);

export default function ModelPerformancePage() {
  const { isMock } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    if (isMock) {
      setData(MOCK_METRICS);
      setLoading(false);
      return;
    }
    api
      .get("/model-metrics")
      .then((res) => setData(res.data))
      .catch((err) => setError(err.response?.data?.detail || "Failed to load model metrics"))
      .finally(() => setLoading(false));
  }, [isMock]);

  if (loading) return <div className="card">Loading model metrics...</div>;
  if (error) return <div className="alert alert-error">{error}</div>;
  if (!data) return null;

  const valRows = data.metrics.filter((m) => m.split === "validation");
  const testRows = data.metrics.filter((m) => m.split === "test");

  const barData = {
    labels: valRows.map((r) => r.model.toUpperCase()),
    datasets: [
      {
        label: "Validation 7-day WAPE",
        data: valRows.map((r) => r.wape_7d),
        backgroundColor: "#0f766e",
      },
      {
        label: "Test 7-day WAPE",
        data: valRows.map((r) => testRows.find((t) => t.model === r.model)?.wape_7d ?? 0),
        backgroundColor: "#64748b",
      },
    ],
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <div className="card">
        <h2>ML Model Performance &amp; Model Card</h2>
        <div className="kpi-sub">
          Version: <strong>{data.model_card?.model_version}</strong> • Trained through:{" "}
          <strong>{data.model_card?.trained_through}</strong> • Data source:{" "}
          <strong>{data.model_card?.data_source || "pharmacy:salesdaily.csv"}</strong>
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 12 }}>
          {Object.entries(data.model_card?.champion_per_class || {}).map(([cls, mod]) => (
            <span key={cls} className="badge badge-ok">
              {cls}: {String(mod).toUpperCase()}
            </span>
          ))}
        </div>
      </div>

      <div className="card">
        <h3>7-Day WAPE Comparison (Lower is Better)</h3>
        <div style={{ height: 290 }}>
          <Bar data={barData} options={{ responsive: true, maintainAspectRatio: false }} />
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
            {data.metrics.map((m, idx) => (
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
    </div>
  );
}
