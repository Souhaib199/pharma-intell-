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

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly detail?: unknown,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

const BASE = import.meta.env.VITE_API_BASE_URL ?? '';

function csrfToken(): string | null {
  const match = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

type Query = Record<string, string | number | boolean | undefined | null>;

function withQuery(path: string, query?: Query) {
  if (!query) return path;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== '') {
      params.set(key, String(value));
    }
  }
  const qs = params.toString();
  return qs ? `${path}?${qs}` : path;
}

async function request<T>(
  method: string,
  path: string,
  options: { query?: Query; body?: unknown; idempotencyKey?: string } = {},
): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };

  if (options.body !== undefined) headers['Content-Type'] = 'application/json';

  // Mutations carry CSRF. The server enforces it; this is the client half.
  if (method !== 'GET') {
    const token = csrfToken();
    if (token) headers['X-CSRF-Token'] = token;
    // At-least-once delivery means retries. Every mutation is replayable.
    if (options.idempotencyKey) headers['Idempotency-Key'] = options.idempotencyKey;
  }

  const response = await fetch(`${BASE}${withQuery(path, options.query)}`, {
    method,
    headers,
    credentials: 'include',
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
  });

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  const payload = text ? JSON.parse(text) : undefined;

  if (!response.ok) {
    const message =
      (payload && (payload.detail?.message || payload.detail || payload.message)) ??
      `Request failed with status ${response.status}`;
    throw new ApiError(response.status, String(message), payload);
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

  post: <T>(path: string, body?: unknown, idempotencyKey?: string) =>
    request<T>('POST', path, { body, idempotencyKey }),

  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, { body }),
};

export type { paths };
