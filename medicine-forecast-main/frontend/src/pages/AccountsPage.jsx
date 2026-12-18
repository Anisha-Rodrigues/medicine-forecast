import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";

export default function AccountsPage() {
  const { user, isMock } = useAuth();
  const [users, setUsers] = useState([]);
  const [form, setForm] = useState({
    username: "",
    full_name: "",
    password: "",
    role: "staff",
  });
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const loadUsers = async () => {
    setLoading(true);
    setError("");
    if (isMock) {
      setUsers([
        { user_id: 1, username: "owner", full_name: "Dr. Ananya Sharma", role: "owner", is_active: true },
        { user_id: 2, username: "staff", full_name: "Ravi Kumar", role: "staff", is_active: true },
      ]);
      setLoading(false);
      return;
    }
    try {
      const res = await api.get("/auth/users");
      setUsers(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load user accounts");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadUsers();
  }, [isMock]);

  const handleCreate = async (e) => {
    e.preventDefault();
    setMsg("");
    setError("");
    try {
      if (isMock) {
        setUsers((prev) => [
          ...prev,
          { user_id: Date.now(), username: form.username, full_name: form.full_name, role: form.role, is_active: true },
        ]);
        setMsg(`Created ${form.role} account "${form.username}" [Mock].`);
      } else {
        await api.post("/auth/users", form);
        setMsg(`Created ${form.role} account "${form.username}".`);
        await loadUsers();
      }
      setForm({ username: "", full_name: "", password: "", role: "staff" });
    } catch (err) {
      setError(err.response?.data?.detail || "Could not create user account");
    }
  };

  const toggleActive = async (target) => {
    setMsg("");
    setError("");
    try {
      if (isMock) {
        setUsers((prev) => prev.map((u) => (u.user_id === target.user_id ? { ...u, is_active: !u.is_active } : u)));
        return;
      }
      await api.patch(`/auth/users/${target.user_id}`, { is_active: !target.is_active });
      setMsg(`Updated status for ${target.username}.`);
      await loadUsers();
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to update account");
    }
  };

  return (
    <div className="grid grid-2">
      <div className="card">
        <h2>Create Account (Owner Only)</h2>
        {msg && <div className="alert alert-success">{msg}</div>}
        {error && <div className="alert alert-error">{error}</div>}
        <form onSubmit={handleCreate}>
          <div className="form-row">
            <label>Username</label>
            <input
              value={form.username}
              onChange={(e) => setForm({ ...form, username: e.target.value })}
              minLength={2}
              required
            />
          </div>
          <div className="form-row">
            <label>Full Name</label>
            <input
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              minLength={2}
              required
            />
          </div>
          <div className="form-row">
            <label>Password</label>
            <input
              type="password"
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              minLength={4}
              required
            />
          </div>
          <div className="form-row">
            <label>Role</label>
            <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              <option value="staff">Staff</option>
              <option value="owner">Owner</option>
            </select>
          </div>
          <button className="btn btn-primary">Create Account</button>
        </form>
      </div>

      <div className="card">
        <h3>Registered Accounts ({users.length})</h3>
        {loading ? (
          <div>Loading accounts...</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Username</th>
                <th>Name</th>
                <th>Role</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.user_id}>
                  <td><strong>{u.username}</strong></td>
                  <td>{u.full_name}</td>
                  <td>
                    <span className={`badge ${u.role === "owner" ? "badge-ok" : "badge-amber"}`}>
                      {u.role.toUpperCase()}
                    </span>
                  </td>
                  <td>
                    <span className={`badge ${u.is_active ? "badge-ok" : "badge-expired"}`}>
                      {u.is_active ? "Active" : "Disabled"}
                    </span>
                  </td>
                  <td>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      disabled={u.user_id === user?.user_id}
                      onClick={() => toggleActive(u)}
                    >
                      {u.is_active ? "Disable" : "Enable"}
                    </button>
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
