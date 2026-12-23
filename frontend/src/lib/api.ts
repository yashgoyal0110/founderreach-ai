const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export class ApiError extends Error {
  status: number;
  detail: string;
  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("fr_access_token");
}

export function setStoredToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem("fr_access_token", token);
  else window.localStorage.removeItem("fr_access_token");
}

let inflightRefresh: Promise<string | null> | null = null;

async function trySilentRefresh(): Promise<string | null> {
  if (!inflightRefresh) {
    inflightRefresh = (async () => {
      try {
        const r = await fetch(`${API_BASE}/auth/refresh`, {
          method: "POST",
          credentials: "include",
        });
        if (!r.ok) return null;
        const data = (await r.json()) as { access_token?: string };
        if (data?.access_token) {
          setStoredToken(data.access_token);
          return data.access_token;
        }
        return null;
      } catch {
        return null;
      } finally {
        inflightRefresh = null;
      }
    })();
  }
  return inflightRefresh;
}

const NO_REFRESH_PATHS = new Set(["/auth/login", "/auth/token-login", "/auth/refresh", "/auth/register", "/auth/logout"]);

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const buildHeaders = (tokenOverride?: string | null) => {
    const headers = new Headers(init.headers || {});
    const token = tokenOverride !== undefined ? tokenOverride : getStoredToken();
    if (token && !headers.has("Authorization")) {
      headers.set("Authorization", `Bearer ${token}`);
    } else if (tokenOverride) {
      headers.set("Authorization", `Bearer ${tokenOverride}`);
    }
    const isFormData = typeof FormData !== "undefined" && init.body instanceof FormData;
    if (!isFormData && !headers.has("Content-Type") && init.body) {
      headers.set("Content-Type", "application/json");
    }
    return headers;
  };

  let res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: buildHeaders(),
    credentials: "include",
  });

  // Automatically refresh session once on 401 so active users are never abruptly logged out
  if (res.status === 401 && !NO_REFRESH_PATHS.has(path)) {
    const refreshedToken = await trySilentRefresh();
    if (refreshedToken) {
      res = await fetch(`${API_BASE}${path}`, {
        ...init,
        headers: buildHeaders(refreshedToken),
        credentials: "include",
      });
    } else {
      setStoredToken(null);
    }
  }

  if (res.status === 204) {
    return undefined as T;
  }
  const text = await res.text();
  let json: unknown = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = null;
  }

  if (!res.ok) {
    const detail =
      (json && typeof json === "object" && "detail" in json && typeof (json as { detail: unknown }).detail === "string"
        ? (json as { detail: string }).detail
        : res.statusText) || "Request failed";
    throw new ApiError(res.status, detail);
  }
  return json as T;
}

export async function fetchHealthStatus(): Promise<{
  status: string;
  database: string;
  integrations: { gemini_configured: boolean; gmail_oauth_configured: boolean; outlook_oauth_configured: boolean };
}> {
  const root = API_BASE.replace(/\/api\/v1\/?$/, "");
  const res = await fetch(`${root}/health`, { cache: "no-store" });
  return res.json();
}
