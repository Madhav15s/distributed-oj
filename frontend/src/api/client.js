import axios from "axios";

// Same-origin by default: nginx (docker compose), the Vite dev proxy and the
// single-container deployment all route /api and /ws to the backend.
export const API_URL = import.meta.env.VITE_API_URL || "/api";

function defaultWsUrl() {
  const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${scheme}//${window.location.host}`;
}

export const WS_URL = import.meta.env.VITE_WS_URL || defaultWsUrl();

export const api = axios.create({
  baseURL: API_URL,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("oj_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    // Expired or revoked token: forget it so the UI shows the logged-out state.
    if (error?.response?.status === 401 && localStorage.getItem("oj_token")) {
      localStorage.removeItem("oj_token");
      window.dispatchEvent(new Event("oj:logout"));
    }
    return Promise.reject(error);
  },
);

export function unwrapError(error) {
  const detail = error?.response?.data?.detail;
  if (Array.isArray(detail)) {
    // FastAPI validation errors
    return detail.map((item) => `${item.loc?.slice(1).join(".") || "field"}: ${item.msg}`).join("; ");
  }
  return detail || error?.message || "Request failed";
}
