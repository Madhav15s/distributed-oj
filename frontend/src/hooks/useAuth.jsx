import { createContext, useContext, useEffect, useMemo, useState } from "react";

import { api } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const onLogout = () => setUser(null);
    window.addEventListener("oj:logout", onLogout);
    return () => window.removeEventListener("oj:logout", onLogout);
  }, []);

  useEffect(() => {
    if (!localStorage.getItem("oj_token")) {
      setLoading(false);
      return;
    }
    api
      .get("/auth/me")
      .then((response) => setUser(response.data))
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, []);

  async function login(username, password) {
    const form = new URLSearchParams();
    form.set("username", username);
    form.set("password", password);
    const response = await api.post("/auth/login", form);
    localStorage.setItem("oj_token", response.data.access_token);
    setUser(response.data.user);
  }

  async function register(payload) {
    await api.post("/auth/register", payload);
    await login(payload.username, payload.password);
  }

  function logout() {
    localStorage.removeItem("oj_token");
    setUser(null);
  }

  const value = useMemo(() => ({ user, loading, login, register, logout }), [user, loading]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}
