/**
 * Employee Portal REST client wired to FastAPI backend (${VITE_API_BASE_URL}/api/v1).
 * Handles JWT access + rotating refresh tokens and uniform ErrorEnvelope parsing.
 */

const RAW_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
export const API_BASE = RAW_BASE.replace(/\/+$/, "");
const API_V1 = `${API_BASE}/api/v1`;

const STORAGE_KEY = "ewp_employee_session_v1";

export function loadSession() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function saveSession(session) {
  if (session) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  } else {
    localStorage.removeItem(STORAGE_KEY);
  }
}

async function parseError(res) {
  try {
    const data = await res.json();
    if (data?.error?.message) {
      const err = new Error(data.error.message);
      err.code = data.error.code || `HTTP_${res.status}`;
      err.status = res.status;
      return err;
    }
    if (data?.detail) {
      return new Error(typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail));
    }
  } catch {
    // ignore non-JSON body
  }
  const err = new Error(`Request failed (${res.status})`);
  err.status = res.status;
  return err;
}

let refreshPromise = null;

async function refreshTokens() {
  const sess = loadSession();
  if (!sess?.refresh_token) return null;
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const res = await fetch(`${API_V1}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: sess.refresh_token }),
      });
      if (!res.ok) {
        saveSession(null);
        return null;
      }
      const next = await res.json();
      saveSession(next);
      return next;
    })().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

export async function apiRequest(path, { method = "GET", body, headers = {}, retry = true } = {}) {
  const sess = loadSession();
  const finalHeaders = { ...headers };
  if (!(body instanceof FormData) && body !== undefined && !finalHeaders["Content-Type"]) {
    finalHeaders["Content-Type"] = "application/json";
  }
  if (sess?.access_token) {
    finalHeaders.Authorization = `Bearer ${sess.access_token}`;
  }

  const res = await fetch(`${API_V1}${path}`, {
    method,
    headers: finalHeaders,
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
  });

  if (res.status === 401 && retry && sess?.refresh_token) {
    const refreshed = await refreshTokens();
    if (refreshed?.access_token) {
      return apiRequest(path, { method, body, headers, retry: false });
    }
  }

  if (!res.ok) {
    throw await parseError(res);
  }
  if (res.status === 204) return null;
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) return res.json();
  return res.text();
}

export async function loginUser(email, password) {
  const data = await apiRequest("/auth/login", {
    method: "POST",
    body: { email, password },
    retry: false,
  });
  if (data?.user?.role === "SUPER_ADMIN") {
    throw new Error("Super Admin accounts must sign in through the isolated Super Admin Portal.");
  }
  saveSession(data);
  return data;
}

export async function logoutUser() {
  const sess = loadSession();
  try {
    if (sess?.access_token) {
      await apiRequest("/auth/logout", {
        method: "POST",
        body: { refresh_token: sess.refresh_token || null },
        retry: false,
      });
    }
  } catch {
    // clear local session regardless
  } finally {
    saveSession(null);
  }
}

export async function downloadCsvReport(reportType) {
  const text = await apiRequest(`/reports/${reportType}?format=csv`);
  const blob = new Blob([text], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${reportType}_report.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
