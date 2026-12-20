export class HttpError extends Error {
  readonly status: number;
  readonly code: string;
  readonly retryable: boolean;

  constructor(status: number, code: string, message: string, retryable: boolean) {
    super(message);
    this.name = 'HttpError';
    this.status = status;
    this.code = code;
    this.retryable = retryable;
  }
}

type Listener = () => void;
const unauthenticatedListeners = new Set<Listener>();

/**
 * Called whenever the API answers 401 `unauthenticated` (sign-in cookie missing or expired), for JSON and SSE calls
 * alike. The auth store subscribes to show the sign-in screen. Returns an unsubscribe function.
 */
export function onUnauthenticated(listener: Listener): () => void {
  unauthenticatedListeners.add(listener);
  return () => unauthenticatedListeners.delete(listener);
}

/** Turn a non-2xx response with the contract's `{"error": {...}}` envelope into an HttpError. */
export async function errorFromResponse(res: Response): Promise<HttpError> {
  const payload = (await res.json().catch(() => null)) as {
    error?: { code?: string; message?: string; retryable?: boolean };
  } | null;
  const err = payload?.error;
  if (res.status === 401 && err?.code === 'unauthenticated') unauthenticatedListeners.forEach((l) => l());
  return new HttpError(
    res.status,
    err?.code ?? `http_${res.status}`,
    err?.message ?? `Request failed (${res.status})`,
    err?.retryable ?? res.status >= 500,
  );
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'DELETE';
  body?: unknown;
  /** Default 15 s. */
  timeoutMs?: number;
}

/** fetch wrapper: JSON in and out, the contract's error envelope → HttpError, and a timeout. */
export async function requestJson<T>(url: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, timeoutMs = 15_000 } = options;
  let res: Response;
  try {
    res = await fetch(url, {
      method,
      headers:
        body === undefined
          ? { Accept: 'application/json' }
          : { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (e) {
    const timedOut = e instanceof DOMException && e.name === 'TimeoutError';
    throw new HttpError(
      0,
      timedOut ? 'timeout' : 'network',
      timedOut ? 'The request timed out' : 'Connection lost',
      true,
    );
  }
  if (!res.ok) throw await errorFromResponse(res);
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

/** Build a URL with query params. */
export function withQuery(path: string, params: Record<string, string>): string {
  const qs = new URLSearchParams(params).toString();
  return qs ? `${path}?${qs}` : path;
}
