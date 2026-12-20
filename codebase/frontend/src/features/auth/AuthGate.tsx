import { useEffect, type ReactNode } from 'react';
import { Spinner } from '@/components/ui/Spinner';
import { SignInPage } from './SignInPage';
import { useAuthStore } from './store';

/**
 * Renders the app only after sign-in. It wraps the router instead of redirecting, so a deep link (/c/<id>) opens
 * where it pointed once the password is accepted. The APIs enforce the same check; this is only the UI side.
 */
export function AuthGate({ children }: { children: ReactNode }) {
  const status = useAuthStore((s) => s.status);

  useEffect(() => {
    void useAuthStore.getState().check();
  }, []);

  if (status === 'checking') {
    return (
      <div className="flex h-dvh items-center justify-center bg-background">
        <Spinner size={28} label="Checking sign-in" />
      </div>
    );
  }
  return status === 'signed_in' ? children : <SignInPage />;
}
