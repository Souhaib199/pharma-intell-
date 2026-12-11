import type { paths } from './schema';

/**
 * Typed fetch wrapper over the backend.
 *
 * Paths and response shapes come from `schema.d.ts`, which is generated from
 * the backend's own OpenAPI document. A contract change on the server becomes
 * a TypeScript error here rather than a runtime surprise.
 *
 * Regenerate with:  npm run api:types
 */

/**
 * Every error this API returns, including validation failures and bare HTTP
 * errors, arrives in one envelope:
 *
 *   { "error": { "code": "...", "message": "...", "request_id": "...",
 *                "details": ... } }
 *
 * `code` is the stable identifier to branch on; `message` is for the reader.
 * `requestId` is what a user can quote when something needs chasing in the
 * server logs.
 */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly code: string = 'unknown',
    readonly requestId?: string,
    readonly details?: unknown,
  ) {
    super(message);
    this.name = 'ApiError';
  }

  /** The session is gone or was never there. Callers sign the user out. */
  get isUnauthenticated(): boolean {
    return this.status === 401;
  }

  /** Signed in, but this account does not hold the permission. */
  get isForbidden(): boolean {
    return this.status === 403;
  }
}

const BASE = import.meta.env.VITE_API_BASE_URL ?? '';

/**
 * The two session realms, and the cookies that carry them.
 *
 * Staff and pharmacists authenticate separately: the depot's own people hold a
 * `pharma_session`, a pharmacy portal login holds a `pharma_portal_session`,
 * and the server checks the CSRF cookie belonging to whichever realm the route
 * lives in. The realm is derived from the path rather than passed by the
 * caller, because a caller that has to remember will eventually forget, and
 * the failure is a rejected mutation rather than a type error.
 */
const CSRF_COOKIE = {
  staff: 'pharma_csrf',
  portal: 'pharma_portal_csrf',
} as const;

export type Realm = keyof typeof CSRF_COOKIE;

export function realmOf(path: string): Realm {
  return path.startsWith('/api/v1/portal/') ? 'portal' : 'staff';
}

/**
 * A session can expire while a screen is open, and the next request is how we
 * find out. Rather than leaving each caller to recognise that, the client
 * announces it once and whoever holds the session state reacts.
 *
 * The login routes are exempt: a rejected password is not an expired session,
 * and treating it as one would make the sign-out path fire on every typo.
 */
type Listener = () => void;
const sessionLostListeners = new Set<Listener>();
const LOGIN_PATHS = new Set([
  '/api/v1/auth/login',
  '/api/v1/portal/login',
  '/api/v1/portal/activate',
]);

export function onSessionLost(listener: Listener): () => void {
  sessionLostListeners.add(listener);
  return () => {
    sessionLostListeners.delete(listener);
  };
}

function announceSessionLost(path: string): void {
  if (LOGIN_PATHS.has(path)) return;
  for (const listener of sessionLostListeners) listener();
}

/**
 * The anti-forgery token the server handed over with the session, kept in
 * memory. It is derived from the session itself, so it still works when the
 * CSRF cookie never reached the browser: a proxy in front of the API can pass
 * on only one of the two cookies a login sets. The cookie stays the fallback.
 */
const csrfTokens: Partial<Record<Realm, string>> = {};

export function setCsrfToken(realm: Realm, token: string | null | undefined): void {
  if (token) csrfTokens[realm] = token;
  else delete csrfTokens[realm];
}

function readCookie(name: string): string | null {
  // Cookie names here are fixed literals, so there is nothing to escape.
  const match = document.cookie.match(new RegExp(`(?:^|;\\s*)${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

type Scalar = string | number | boolean | undefined | null;
type Query = Record<string, Scalar | readonly Scalar[]>;

function withQuery(path: string, query?: Query) {
  if (!query) return path;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    // A repeated parameter, which is how the API spells a list: appended
    // rather than set, or each value would overwrite the last.
    for (const item of Array.isArray(value) ? value : [value]) {
      if (item !== undefined && item !== null && item !== '') {
        params.append(key, String(item));
      }
    }
  }
  const qs = params.toString();
  return qs ? `${path}?${qs}` : path;
}

function toApiError(status: number, payload: unknown): ApiError {
  const envelope =
    payload && typeof payload === 'object' && 'error' in payload
      ? (payload as { error: Record<string, unknown> }).error
      : undefined;

  const message =
    typeof envelope?.message === 'string' && envelope.message
      ? envelope.message
      : `Request failed with status ${status}`;

  return new ApiError(
    status,
    message,
    typeof envelope?.code === 'string' ? envelope.code : 'unknown',
    typeof envelope?.request_id === 'string' ? envelope.request_id : undefined,
    envelope?.details,
  );
}

async function request<T>(
  method: string,
  path: string,
  options: { query?: Query; body?: unknown; form?: FormData; idempotencyKey?: string } = {},
): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };

  // A FormData body sets its own multipart Content-Type, boundary included.
  if (options.body !== undefined && !options.form) headers['Content-Type'] = 'application/json';

  // Mutations carry CSRF. The server enforces it; this is the client half.
  if (method !== 'GET') {
    const realm = realmOf(path);
    const token = csrfTokens[realm] ?? readCookie(CSRF_COOKIE[realm]);
    if (token) headers['X-CSRF-Token'] = token;
    // At-least-once delivery means retries. Every mutation is replayable.
    if (options.idempotencyKey) headers['Idempotency-Key'] = options.idempotencyKey;
  }

  let response: Response;
  try {
    response = await fetch(`${BASE}${withQuery(path, options.query)}`, {
      method,
      headers,
      credentials: 'include',
      body: options.form ?? (options.body === undefined ? undefined : JSON.stringify(options.body)),
    });
  } catch {
    // No status to report: the request never reached the server.
    throw new ApiError(0, 'Could not reach the server', 'network_unreachable');
  }

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  let payload: unknown;
  try {
    payload = text ? JSON.parse(text) : undefined;
  } catch {
    if (response.ok)
      throw new ApiError(response.status, 'Malformed response', 'malformed_response');
    throw new ApiError(response.status, `Request failed with status ${response.status}`);
  }

  if (!response.ok) {
    if (response.status === 401) announceSessionLost(path);
    throw toApiError(response.status, payload);
  }

  return payload as T;
}

type GetPath = {
  [K in keyof paths]: paths[K] extends { get: unknown } ? K : never;
}[keyof paths];

type GetResponse<P extends GetPath> = paths[P] extends {
  get: { responses: { 200: { content: { 'application/json': infer R } } } };
}
  ? R
  : never;

export const api = {
  get: <P extends GetPath>(path: P, query?: Query) =>
    request<GetResponse<P>>('GET', path as string, { query }),

  /**
   * A GET whose path carries an id, so it cannot be one of the literals
   * above. The caller states the response type, because interpolating the
   * path is exactly the point at which the generated map stops helping.
   */
  getAt: <T>(path: string, query?: Query) => request<T>('GET', path, { query }),

  post: <T>(path: string, body?: unknown, idempotencyKey?: string) =>
    request<T>('POST', path, { body, idempotencyKey }),

  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, { body }),

  put: <T>(path: string, body?: unknown) => request<T>('PUT', path, { body }),

  /** `delete` is a reserved word as a property name in some tooling. */
  remove: <T = void>(path: string) => request<T>('DELETE', path),

  /**
   * A file, sent as multipart form data. The browser sets the boundary, so
   * no Content-Type is set here.
   */
  upload: <T>(path: string, form: FormData) => request<T>('POST', path, { form }),
};

/** A full address for a link the browser follows itself, such as a download. */
export function apiUrl(path: string): string {
  return `${BASE}${path}`;
}

export type { paths };
