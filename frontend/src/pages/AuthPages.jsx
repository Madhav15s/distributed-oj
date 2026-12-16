import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";

import { unwrapError } from "../api/client";
import { useAuth } from "../hooks/useAuth.jsx";

function AuthShell({ mode }) {
  const { user, login, register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ username: "", email: "", password: "" });
  const [error, setError] = useState("");
  if (user) return <Navigate to="/" replace />;

  async function submit(event) {
    event.preventDefault();
    setError("");
    try {
      if (mode === "register") await register(form);
      else await login(form.username, form.password);
      navigate("/");
    } catch (err) {
      setError(unwrapError(err));
    }
  }

  return (
    <div className="mx-auto max-w-md">
      <h1 className="mb-5 text-2xl font-semibold">{mode === "register" ? "Create account" : "Login"}</h1>
      <form onSubmit={submit} className="panel space-y-4">
        <label className="field">
          <span>{mode === "register" ? "Username" : "Username or email"}</span>
          <input value={form.username} onChange={(event) => setForm({ ...form, username: event.target.value })} required />
        </label>
        {mode === "register" && (
          <label className="field">
            <span>Email</span>
            <input type="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} required />
          </label>
        )}
        <label className="field">
          <span>Password</span>
          <input type="password" minLength={mode === "register" ? 8 : undefined} value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} required />
        </label>
        {error && <p className="text-sm text-rose-700">{error}</p>}
        <button className="button-primary w-full" type="submit">
          {mode === "register" ? "Register" : "Login"}
        </button>
      </form>
    </div>
  );
}

export function LoginPage() {
  return <AuthShell mode="login" />;
}

export function RegisterPage() {
  return <AuthShell mode="register" />;
}
