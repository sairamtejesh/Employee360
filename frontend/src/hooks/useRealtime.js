import { useCallback, useEffect, useRef, useState } from "react";
import { clearSession, getAccessToken, getRefreshToken, saveTokens } from "../utils/auth.js";

const TOKEN_REFRESH_SKEW_SECONDS = 120;

function apiBaseUrl() {
  const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL || "/api";
  const browserIsLocal = ["localhost", "127.0.0.1", "::1"].includes(window.location.hostname);
  const configuredApiIsLocal = /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(?::|\/|$)/i.test(configuredApiBaseUrl);
  return (configuredApiIsLocal && !browserIsLocal ? "/api" : configuredApiBaseUrl).replace(/\/$/, "");
}

function parseJwtPayload(token) {
  try {
    const payload = token.split(".")[1];
    const normalized = payload.replace(/-/g, "+").replace(/_/g, "/");
    const padded = normalized.padEnd(normalized.length + ((4 - (normalized.length % 4)) % 4), "=");
    return JSON.parse(window.atob(padded));
  } catch {
    return {};
  }
}

function tokenExpiresSoon(token) {
  const exp = parseJwtPayload(token).exp;
  if (!exp) return false;
  return exp - Math.floor(Date.now() / 1000) <= TOKEN_REFRESH_SKEW_SECONDS;
}

async function refreshAccessToken() {
  const refresh = getRefreshToken();
  if (!refresh) return "";
  const response = await fetch(`${apiBaseUrl()}/auth/refresh/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh }),
  });
  if (!response.ok) throw new Error("Refresh failed");
  const payload = await response.json();
  const tokens = payload?.data || payload;
  await saveTokens(tokens);
  return tokens.access || getAccessToken();
}

async function realtimeToken(forceRefresh = false) {
  const token = getAccessToken();
  if (!token) return "";
  if (!forceRefresh && !tokenExpiresSoon(token)) return token;
  return refreshAccessToken();
}

function websocketBaseUrl() {
  const browserIsLocal = ["localhost", "127.0.0.1", "::1"].includes(window.location.hostname);
  const configuredWebsocketBase = import.meta.env.VITE_WS_BASE_URL;
  const configuredWebsocketIsLocal = /^wss?:\/\/(localhost|127\.0\.0\.1|\[::1\])(?::|\/|$)/i.test(configuredWebsocketBase || "");
  if (configuredWebsocketBase && (!configuredWebsocketIsLocal || browserIsLocal)) return configuredWebsocketBase.replace(/\/$/, "");
  const configuredApiBase = import.meta.env.VITE_API_BASE_URL;
  const configuredApiIsLocal = /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(?::|\/|$)/i.test(configuredApiBase || "");
  if (configuredApiBase?.startsWith("http") && (!configuredApiIsLocal || browserIsLocal)) {
    return configuredApiBase.replace(/\/api\/?$/, "").replace(/^http:/, "ws:").replace(/^https:/, "wss:");
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}`;
}

function websocketPath() {
  return import.meta.env.VITE_WS_PATH || "/api/ws/realtime/";
}

export default function useRealtime(enabled = true) {
  const socketRef = useRef(null);
  const retryTimerRef = useRef(null);
  const heartbeatTimerRef = useRef(null);
  const reconnectAttemptRef = useRef(0);
  const manualCloseRef = useRef(false);
  const enabledRef = useRef(enabled);
  const [status, setStatus] = useState(enabled ? "connecting" : "disabled");

  useEffect(() => {
    enabledRef.current = enabled;
  }, [enabled]);

  const connect = useCallback(async (forceRefresh = false) => {
    if (!enabledRef.current) {
      setStatus("disabled");
      return;
    }
    if (socketRef.current?.readyState === WebSocket.OPEN || socketRef.current?.readyState === WebSocket.CONNECTING) return;

    let token = "";
    try {
      token = await realtimeToken(forceRefresh);
    } catch {
      clearSession();
    }
    if (!token) {
      setStatus("disabled");
      return;
    }

    manualCloseRef.current = false;
    setStatus("connecting");
    window.clearTimeout(retryTimerRef.current);
    const socket = new WebSocket(`${websocketBaseUrl()}${websocketPath()}?token=${encodeURIComponent(token)}`);
    socketRef.current = socket;

    socket.onopen = () => {
      reconnectAttemptRef.current = 0;
      setStatus("connected");
      window.clearInterval(heartbeatTimerRef.current);
      heartbeatTimerRef.current = window.setInterval(() => {
        if (socket.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify({ event: "connection.ping", payload: { at: Date.now() } }));
        }
      }, 25000);
    };

    socket.onmessage = (message) => {
      try {
        const data = JSON.parse(message.data);
        window.dispatchEvent(new CustomEvent("employee360:realtime", { detail: data }));
        if (data.event) {
          window.dispatchEvent(new CustomEvent(`employee360:${data.event}`, { detail: data.payload || {} }));
        }
      } catch {
        // Ignore malformed socket frames.
      }
    };

    socket.onerror = () => {
      if (socketRef.current === socket) setStatus("disconnected");
    };
    socket.onclose = (event) => {
      if (socketRef.current !== socket) return;
      window.clearInterval(heartbeatTimerRef.current);
      socketRef.current = null;
      if (manualCloseRef.current || !enabledRef.current) return;
      setStatus("reconnecting");
      reconnectAttemptRef.current += 1;
      const delay = Math.min(30000, 1000 * 2 ** Math.min(reconnectAttemptRef.current, 5));
      retryTimerRef.current = window.setTimeout(() => connect(event.code === 4401), delay);
    };
  }, []);

  useEffect(() => {
    connect();
    return () => {
      manualCloseRef.current = true;
      window.clearTimeout(retryTimerRef.current);
      window.clearInterval(heartbeatTimerRef.current);
      socketRef.current?.close(1000, "layout unmounted");
    };
  }, [connect]);

  const send = useCallback((event, payload = {}) => {
    if (socketRef.current?.readyState === WebSocket.OPEN) {
      socketRef.current.send(JSON.stringify({ event, payload }));
      return true;
    }
    return false;
  }, []);

  useEffect(() => {
    if (!enabled) return undefined;
    window.employee360SendRealtime = send;
    window.employee360RealtimeStatus = status;
    return () => {
      if (window.employee360SendRealtime === send) delete window.employee360SendRealtime;
      if (window.employee360RealtimeStatus === status) delete window.employee360RealtimeStatus;
    };
  }, [enabled, send, status]);

  return { status, send };
}
