const TOKEN_KEY = "owt_tokens";
const USER_KEY = "owt_user";
const SESSION_KEY = "employee360_session";

let tokenCache = readJson(TOKEN_KEY, {});
let userCache = readJson(USER_KEY, null);
let sessionCache = readJson(SESSION_KEY, null);

function readJson(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key) || JSON.stringify(fallback));
  } catch {
    return fallback;
  }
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

export function getAuthenticatedUserId() {
  const cachedUser = readJson(USER_KEY, userCache);
  if (cachedUser?.id) return String(cachedUser.id);
  const session = readJson(SESSION_KEY, sessionCache || {});
  if (session?.userId) return String(session.userId);
  const token = getAccessToken();
  const payload = token ? parseJwtPayload(token) : {};
  return String(payload.user_id || payload.userId || payload.sub || "");
}

export function saveSession(payload) {
  const tokens = JSON.stringify({ access: payload.access, refresh: payload.refresh });
  const user = JSON.stringify(payload.user);
  const session = JSON.stringify(normalizeSession(payload));
  localStorage.setItem(TOKEN_KEY, tokens);
  localStorage.setItem(USER_KEY, user);
  localStorage.setItem(SESSION_KEY, session);
  tokenCache = JSON.parse(tokens);
  userCache = JSON.parse(user);
  sessionCache = JSON.parse(session);
  return Promise.resolve();
}

function normalizeSession(payload) {
  const user = payload.user || {};
  return {
    token: payload.access || "",
    refreshToken: payload.refresh || "",
    userId: user.id || "",
    email: user.email || "",
    role: user.role || "",
    isLoggedIn: Boolean(payload.access),
  };
}

export function getAccessToken() {
  tokenCache = readJson(TOKEN_KEY, tokenCache || {});
  return tokenCache?.access;
}

export function getRefreshToken() {
  tokenCache = readJson(TOKEN_KEY, tokenCache || {});
  return tokenCache?.refresh;
}

export function saveTokens(tokens) {
  const current = readJson(TOKEN_KEY, tokenCache || {});
  const access = tokens.access || current.access || "";
  const tokenUserId = parseJwtPayload(access).user_id || "";
  const next = JSON.stringify({
    access,
    refresh: tokens.refresh || current.refresh,
  });
  const currentSession = readJson(SESSION_KEY, sessionCache || {});
  const nextSession = JSON.stringify({
    ...currentSession,
    token: access || currentSession.token || "",
    refreshToken: tokens.refresh || currentSession.refreshToken || current.refresh || "",
    userId: currentSession.userId || tokenUserId || "",
    isLoggedIn: true,
  });
  localStorage.setItem(TOKEN_KEY, next);
  localStorage.setItem(SESSION_KEY, nextSession);
  tokenCache = JSON.parse(next);
  sessionCache = JSON.parse(nextSession);
  return Promise.resolve();
}

export function saveUser(user) {
  const value = JSON.stringify(user);
  const currentSession = readJson(SESSION_KEY, sessionCache || {});
  const nextSession = JSON.stringify({
    ...currentSession,
    userId: user?.id || currentSession.userId || "",
    email: user?.email || currentSession.email || "",
    role: user?.role || currentSession.role || "",
    isLoggedIn: Boolean(getAccessToken()),
  });
  localStorage.setItem(USER_KEY, value);
  localStorage.setItem(SESSION_KEY, nextSession);
  userCache = JSON.parse(value);
  sessionCache = JSON.parse(nextSession);
  return Promise.resolve();
}

export function getUser() {
  userCache = readJson(USER_KEY, userCache);
  if (userCache) return userCache;
  sessionCache = readJson(SESSION_KEY, sessionCache);
  const tokenUserId = getAuthenticatedUserId();
  if (!sessionCache?.isLoggedIn) return null;
  return {
    id: sessionCache.userId || tokenUserId,
    email: sessionCache.email,
    role: sessionCache.role,
  };
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
  localStorage.removeItem(SESSION_KEY);
  tokenCache = {};
  userCache = null;
  sessionCache = null;
}

export function isAuthenticated() {
  const session = readJson(SESSION_KEY, sessionCache || {});
  return Boolean(getAccessToken() && (getUser() || session?.isLoggedIn));
}

export async function hydrateSession() {}
