import axios from "axios";
import { clearSession, getAccessToken, getRefreshToken, saveTokens } from "../utils/auth.js";

const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL || "/api";
const browserIsLocal = ["localhost", "127.0.0.1", "::1"].includes(window.location.hostname);
const configuredApiIsLocal = /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(?::|\/|$)/i.test(configuredApiBaseUrl);
const apiBaseUrl = (configuredApiIsLocal && !browserIsLocal ? "/api" : configuredApiBaseUrl).replace(/\/$/, "");

const api = axios.create({
  baseURL: apiBaseUrl,
  timeout: 20000
});

let refreshRequest = null;

function normalizeError(payload, status) {
  if (payload?.message) return { ...payload, status };
  if (payload?.detail) return { message: payload.detail, status, data: payload };
  if (payload?.errors) return { message: "Please check the highlighted fields.", status, data: payload };
  if (status === 0) return { message: "No internet connection. Please reconnect and try again.", status };
  if (status === 401) return { message: "Your session expired. Please login again.", status };
  if (status === 403) return { message: "You do not have permission to perform this action.", status };
  if (status === 404) return { message: "The requested item was not found.", status };
  if (status === 429) return { message: "Too many requests. Please wait and try again.", status };
  if (status >= 500) return { message: "Server is temporarily unavailable. Please try again shortly.", status };
  return { message: `Request failed (${status || "network"})`, status, data: payload };
}

api.interceptors.request.use((config) => {
  if (config.skipAuth) return config;
  const token = getAccessToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  (response) => response.data,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original?._retry && getRefreshToken()) {
      original._retry = true;
      try {
        refreshRequest = refreshRequest || axios.post(`${apiBaseUrl}/auth/refresh/`, { refresh: getRefreshToken() });
        const refreshed = await refreshRequest;
        refreshRequest = null;
        const tokens = refreshed.data?.data || refreshed.data;
        await saveTokens(tokens);
        original.headers = original.headers || {};
        original.headers.Authorization = `Bearer ${tokens.access}`;
        return api(original);
      } catch {
        refreshRequest = null;
        clearSession();
      }
    }
    if (error.code === "ECONNABORTED") {
      return Promise.reject({ message: "Request timed out. Please try again.", status: 0 });
    }
    if (!error.response) {
      return Promise.reject({ message: "No internet connection. Please reconnect and try again.", status: 0 });
    }
    if (error.response.status === 401) clearSession();
    return Promise.reject(normalizeError(error.response?.data, error.response?.status));
  }
);

export default api;
