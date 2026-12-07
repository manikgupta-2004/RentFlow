/**
 * Shared HTTP client and authentication token helpers for RentFlow.
 */

const DEFAULT_API_BASE = "http://127.0.0.1:5001/api";

function getApiBase() {
  const meta = document.querySelector('meta[name="rentflow-api-base"]');
  if (meta && meta.content && meta.content.trim()) {
    return meta.content.trim().replace(/\/$/, "");
  }
  if (window.RENTFLOW_API_BASE) {
    return String(window.RENTFLOW_API_BASE).replace(/\/$/, "");
  }
  return DEFAULT_API_BASE;
}

const AuthStore = {
  getToken() {
    return localStorage.getItem("rentflow_token");
  },
  getUser() {
    const raw = localStorage.getItem("rentflow_user");
    if (!raw) return null;
    try {
      return JSON.parse(raw);
    } catch {
      return null;
    }
  },
  saveSession(token, user) {
    localStorage.setItem("rentflow_token", token);
    localStorage.setItem("rentflow_user", JSON.stringify(user));
  },
  clearSession() {
    localStorage.removeItem("rentflow_token");
    localStorage.removeItem("rentflow_user");
  },
};

async function apiRequest(path, options = {}) {
  const url = `${getApiBase()}${path.startsWith("/") ? path : `/${path}`}`;
  const headers = { ...(options.headers || {}) };

  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }

  const token = AuthStore.getToken();
  if (token && !options.skipAuth) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const response = await fetch(url, {
    method: options.method || "GET",
    headers,
    body:
      options.body && typeof options.body !== "string" && !(options.body instanceof FormData)
        ? JSON.stringify(options.body)
        : options.body,
  });

  if (response.status === 401 && !options.skipAuthRedirect) {
    AuthStore.clearSession();
    const p = window.location.pathname;
    if (
      !p.endsWith("owner-login.html") &&
      !p.endsWith("contractor-login.html") &&
      !p.endsWith("login.html") &&
      !p.endsWith("index.html") &&
      p !== "/"
    ) {
      window.location.href = "index.html";
    }
  }

  const contentType = response.headers.get("content-type") || "";
  const payload = contentType.includes("application/json")
    ? await response.json()
    : await response.text();

  if (!response.ok) {
    const message =
      (payload && typeof payload === "object" && (payload.error || payload.msg)) ||
      `Request failed (${response.status})`;
    const err = new Error(message);
    err.status = response.status;
    err.payload = payload;
    throw err;
  }

  return payload;
}

function escapeHtml(value) {
  const div = document.createElement("div");
  div.textContent = value == null ? "" : String(value);
  return div.innerHTML;
}

function formatCurrency(amount) {
  const num = Number(amount);
  if (Number.isNaN(num)) return "-";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
  }).format(num);
}
