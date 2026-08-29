const DEFAULT_API_BASE_URL = "";
const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);
const CSRF_COOKIE_NAME = "pharma_csrf";
const PORTAL_CSRF_COOKIE_NAME = "pharma_portal_csrf";
const MARKET_CSRF_COOKIE_NAME = "pharma_market_csrf";
const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

type ErrorPayload = { error?: { code?: string; message?: string } };

const safeMessages: Record<string, string> = {
  unauthenticated: "Your session has ended. Please sign in again.",
  forbidden: "You do not have permission to perform this action.",
  not_found: "The requested resource was not found.",
  conflict: "This change conflicts with the current workspace state.",
  delete_blocked: "This record cannot be permanently deleted because it is referenced by business history. You can deactivate/archive it instead.",
  last_administrator_protected: "The workspace must retain an active administrator.",
  too_many_attempts: "Too many attempts. Please wait and try again.",
  invalid_credentials: "Invalid email or password.",
  csrf_failed: "This action could not be verified. Refresh and try again.",
  validation_error: "Check the highlighted fields and try again.",
};

export class ApiClientError extends Error {
  constructor(message: string, public readonly status?: number, public readonly code?: string) {
    super(message);
    this.name = "ApiClientError";
  }
}

export function getApiBaseUrl(): string {
  if (
    import.meta.env.PROD &&
    typeof window !== "undefined" &&
    !LOCAL_HOSTS.has(window.location.hostname)
  ) {
    return DEFAULT_API_BASE_URL;
  }
  return (import.meta.env.VITE_API_BASE_URL ?? DEFAULT_API_BASE_URL).replace(/\/$/, "");
}

export function getCsrfToken(path = ""): string | null {
  if (typeof document === "undefined") return null;
  const cookieName = path.startsWith("/api/v1/market")
    ? MARKET_CSRF_COOKIE_NAME
    : path.startsWith("/api/v1/portal") || path.startsWith("/api/v1/professional") || path.startsWith("/api/v1/institution")
      ? PORTAL_CSRF_COOKIE_NAME
      : CSRF_COOKIE_NAME;
  const cookie = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith(`${cookieName}=`));
  return cookie ? decodeURIComponent(cookie.slice(cookieName.length + 1)) : null;
}

function publicErrorMessage(code: string | undefined, status: number): string {
  if (code && safeMessages[code]) return safeMessages[code];
  if (status === 429) return "This request was throttled. Please try again shortly.";
  if (status >= 500) return "The service is temporarily unavailable. Please try again.";
  return "The request could not be completed. Please try again.";
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (MUTATING_METHODS.has(method)) {
    const csrf = getCsrfToken(path);
    if (csrf) headers.set("X-CSRF-Token", csrf);
  }
  let response: Response;
  const controller = init.signal ? null : new AbortController();
  const timeout = controller ? window.setTimeout(() => controller.abort(), 15000) : undefined;
  try {
    response = await fetch(`${getApiBaseUrl()}${path}`, { ...init, credentials: "include", headers, signal: init.signal ?? controller?.signal });
  } catch (cause) {
    throw new ApiClientError(cause instanceof DOMException && cause.name === "AbortError" ? "The API request timed out." : "The API is unavailable.");
  } finally {
    if (timeout !== undefined) window.clearTimeout(timeout);
  }
  if (!response.ok) {
    let payload: ErrorPayload = {};
    try { payload = (await response.json()) as ErrorPayload; } catch { /* Use the safe fallback. */ }
    const code = payload.error?.code;
    if (response.status === 401 && typeof window !== "undefined") {
      const event = path.startsWith("/api/v1/market")
        ? "pharma:market-unauthorized"
        : path.startsWith("/api/v1/professional")
        ? "pharma:professional-unauthorized"
        : path.startsWith("/api/v1/portal")
          ? "pharma:portal-unauthorized"
          : "pharma:unauthorized";
      window.dispatchEvent(new Event(event));
    }
    throw new ApiClientError(publicErrorMessage(code, response.status), response.status, code);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
