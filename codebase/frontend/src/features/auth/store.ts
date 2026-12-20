import { create } from 'zustand';
import { getAuthSession, login, logout } from '@/lib/authClient';
import { HttpError, onUnauthenticated } from '@/lib/http';

export type AuthStatus = 'checking' | 'signed_out' | 'signed_in';

interface AuthState {
  status: AuthStatus;
  /** Shown on the sign-in screen: a wrong password, or the server being unreachable. */
  error: string | null;
  submitting: boolean;
  check: () => Promise<void>;
  signIn: (password: string) => Promise<void>;
  signOut: () => Promise<void>;
}

function messageFor(e: unknown): string {
  if (e instanceof HttpError) {
    if (e.code === 'invalid_password') return "That password isn't right.";
    if (e.code === 'auth_not_configured') return 'Sign-in is not configured on the server yet.';
    if (e.status === 0) return "Can't reach the server. Check your connection and try again.";
  }
  return 'Something went wrong. Try again.';
}

const LINK_KEY = 'access=';

/**
 * Sign-in link: `https://<host>/#access=<URL-encoded password>`. A fragment is never sent to the server, so the
 * password stays out of load balancer logs and the CDN. Read once, then removed from the address bar at once.
 */
function takeLinkPassword(): string | null {
  const parts = window.location.hash.replace(/^#/, '').split('&');
  const entry = parts.find((p) => p.startsWith(LINK_KEY));
  if (entry === undefined) return null;
  const rest = parts.filter((p) => p !== entry && p !== '').join('&');
  const { pathname, search } = window.location;
  window.history.replaceState(window.history.state, '', `${pathname}${search}${rest ? `#${rest}` : ''}`);
  try {
    return decodeURIComponent(entry.slice(LINK_KEY.length)) || null;
  } catch {
    return null; // malformed %-encoding: fall back to the normal sign-in screen
  }
}

async function readSession(): Promise<Pick<AuthState, 'status' | 'error'>> {
  try {
    return { status: (await getAuthSession()) ? 'signed_in' : 'signed_out', error: null };
  } catch (e) {
    return { status: 'signed_out', error: messageFor(e) };
  }
}

// A link sign-in in flight. React StrictMode runs the gate's effect twice in development; the second check() must wait
// for this one instead of racing it with a session check.
let linkSignIn: Promise<void> | null = null;

export const useAuthStore = create<AuthState>()((set) => ({
  status: 'checking',
  error: null,
  submitting: false,

  check: async () => {
    const password = takeLinkPassword();
    if (password) {
      linkSignIn = (async () => {
        try {
          await login(password);
          set({ status: 'signed_in', error: null });
        } catch (e) {
          // A wrong link must not sign out someone whose cookie is still valid.
          const session = await readSession();
          const bad = e instanceof HttpError && e.code === 'invalid_password';
          set(
            session.status === 'signed_in'
              ? session
              : {
                  status: 'signed_out',
                  error: bad ? "That sign-in link's password isn't right." : messageFor(e),
                },
          );
        } finally {
          linkSignIn = null;
        }
      })();
    }
    if (linkSignIn) return linkSignIn;
    set(await readSession());
  },

  signIn: async (password) => {
    set({ submitting: true, error: null });
    try {
      await login(password);
      set({ status: 'signed_in', submitting: false });
    } catch (e) {
      set({ submitting: false, error: messageFor(e) });
    }
  },

  signOut: async () => {
    try {
      await logout();
    } finally {
      set({ status: 'signed_out', error: null });
    }
  },
}));

// Any API call answered 401 `unauthenticated` (cookie expired, password rotated) brings back the sign-in screen.
onUnauthenticated(() => {
  if (useAuthStore.getState().status === 'signed_in') {
    useAuthStore.setState({ status: 'signed_out', error: 'Your session ended. Sign in again.' });
  }
});
