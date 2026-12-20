import { useState, type FormEvent } from 'react';
import { MiracleLogo } from '@/components/brand/MiracleLogo';
import { Icon } from '@/components/ui/Icon';
import { Spinner } from '@/components/ui/Spinner';
import { useAuthStore } from './store';

/** Shared-password sign-in: one field, shown until POST /api/auth/login succeeds. */
export function SignInPage() {
  const [password, setPassword] = useState('');
  const error = useAuthStore((s) => s.error);
  const submitting = useAuthStore((s) => s.submitting);
  const signIn = useAuthStore((s) => s.signIn);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (password && !submitting) void signIn(password);
  };

  return (
    <main className="flex min-h-dvh items-center justify-center bg-background px-4">
      <form
        onSubmit={submit}
        className="w-full max-w-sm rounded-card border border-outline-variant bg-surface p-8"
        aria-labelledby="sign-in-title"
      >
        <MiracleLogo className="mb-8 h-8" />
        <h1 id="sign-in-title" className="flex items-center gap-2 text-xl font-semibold text-heading">
          <Icon name="lock" size={20} className="text-muted-icon" />
          Private workspace
        </h1>
        <p className="mt-2 text-sm text-on-surface-variant">
          This app is for our team and invited guests. Enter the access password to continue.
        </p>

        <label htmlFor="access-password" className="mt-6 block text-sm font-medium text-on-surface">
          Access password
        </label>
        <input
          id="access-password"
          type="password"
          autoComplete="current-password"
          autoFocus
          required
          maxLength={256}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? 'sign-in-error' : undefined}
          className="mt-2 h-11 w-full rounded-control border border-outline bg-surface px-3 text-sm text-on-surface outline-none transition-colors focus:border-accent"
        />
        {error && (
          <p id="sign-in-error" role="alert" className="mt-2 text-sm text-error">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={!password || submitting}
          className="mt-6 inline-flex h-11 w-full items-center justify-center gap-2 rounded-control bg-primary text-sm font-medium text-on-primary transition-colors hover:bg-primary-hover disabled:pointer-events-none disabled:opacity-40"
        >
          {submitting && <Spinner size={16} className="text-on-primary" />}
          Continue
        </button>
      </form>
    </main>
  );
}
