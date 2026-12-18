import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import Layout from "./components/Layout";
import LoginPage from "./pages/LoginPage";
import DashboardPage from "./pages/DashboardPage";
import MedicinesPage from "./pages/MedicinesPage";
import StockInPage from "./pages/StockInPage";
import SalesEntryPage from "./pages/SalesEntryPage";
import InventoryPage from "./pages/InventoryPage";
import ExpiryAlertsPage from "./pages/ExpiryAlertsPage";
import ForecastPage from "./pages/ForecastPage";
import ReorderPage from "./pages/ReorderPage";
import AccountsPage from "./pages/AccountsPage";

function Protected({ children }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

function RoleGuard({ roles, children }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (!roles.includes(user.role)) return <Navigate to="/" replace />;
  return children;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/"
            element={
              <Protected>
                <Layout />
              </Protected>
            }
          >
            <Route index element={<DashboardPage />} />
            <Route
              path="medicines"
              element={
                <RoleGuard roles={["owner"]}>
                  <MedicinesPage />
                </RoleGuard>
              }
            />
            <Route path="stock-in" element={<StockInPage />} />
            <Route path="sales" element={<SalesEntryPage />} />
            <Route path="inventory" element={<InventoryPage />} />
            <Route path="expiry" element={<ExpiryAlertsPage />} />
            <Route
              path="forecast"
              element={
                <RoleGuard roles={["owner"]}>
                  <ForecastPage />
                </RoleGuard>
              }
            />
            <Route path="reorder" element={<ReorderPage />} />
            <Route
              path="accounts"
              element={
                <RoleGuard roles={["owner"]}>
                  <AccountsPage />
                </RoleGuard>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
