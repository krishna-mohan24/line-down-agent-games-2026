const KEY = 'ma-user-id';

function uuid(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') return crypto.randomUUID();
  // randomUUID needs a secure context; the dev server may be opened over plain http on a LAN address.
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

let cached: string | null = null;

/** Anonymous, per-browser user id (no sign-in in the baseline). Stored in localStorage. */
export function getUserId(): string {
  if (cached) return cached;
  let id: string | null = null;
  try {
    id = localStorage.getItem(KEY);
    if (!id) {
      id = `anon-${uuid()}`;
      localStorage.setItem(KEY, id);
    }
  } catch {
    id = id ?? `anon-${uuid()}`;
  }
  cached = id;
  return id;
}
