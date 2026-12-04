import React, { createContext, useContext, useState } from "react";
import { api } from "../api/client";
import { MOCK_USER_OWNER, MOCK_USER_STAFF } from "../mock/mockData";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    const raw = localStorage.getItem("medelex_user");
    return raw ? JSON.parse(raw) : null;
  });
  const [mode, setMode] = useState(() => localStorage.getItem("medelex_mode") || "live");

  const login = async (username, password, useMock = false) => {
    if (useMock) {
      const mockUser = username === "staff" ? MOCK_USER_STAFF : MOCK_USER_OWNER;
      localStorage.setItem("medelex_mode", "mock");
      localStorage.setItem("medelex_user", JSON.stringify(mockUser));
      localStorage.removeItem("medelex_token");
      setMode("mock");
      setUser(mockUser);
      return mockUser;
    }

    const res = await api.post("/auth/login", { username, password });
    const { access_token, user: u } = res.data;
    localStorage.setItem("medelex_mode", "live");
    localStorage.setItem("medelex_token", access_token);
    localStorage.setItem("medelex_user", JSON.stringify(u));
    setMode("live");
    setUser(u);
    return u;
  };

  const logout = () => {
    localStorage.removeItem("medelex_token");
    localStorage.removeItem("medelex_user");
    localStorage.removeItem("medelex_mode");
    setUser(null);
    setMode("live");
  };

  return (
    <AuthContext.Provider value={{ user, mode, isMock: mode === "mock", login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
