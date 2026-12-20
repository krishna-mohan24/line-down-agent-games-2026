import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthGate } from '@/features/auth/AuthGate';
import { useAuthStore } from '@/features/auth/store';
import { requestJson } from '@/lib/http';

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

const unauthenticated = {
  error: { code: 'unauthenticated', message: 'Sign in required.', retryable: false },
};

describe('AuthGate', () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    useAuthStore.setState({ status: 'checking', error: null, submitting: false });
    fetchMock.mockReset();
    vi.stubGlobal('fetch', fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    window.history.replaceState(null, '', '/');
  });

  it('shows the sign-in screen when there is no session, and the app after a good password', async () => {
    fetchMock
      .mockResolvedValueOnce(json(200, { authenticated: false }))
      .mockResolvedValueOnce(
        json(401, { error: { code: 'invalid_password', message: 'x', retryable: false } }),
      )
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    render(<AuthGate>app content</AuthGate>);

    const field = await screen.findByLabelText('Access password');
    expect(screen.queryByText('app content')).toBeNull();

    fireEvent.change(field, { target: { value: 'wrong' } });
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    expect((await screen.findByRole('alert')).textContent).toBe("That password isn't right.");

    fireEvent.change(field, { target: { value: 'right' } });
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    expect(await screen.findByText('app content')).toBeTruthy();
    expect(fetchMock.mock.calls[2]![0]).toBe('/api/auth/login');
    expect(JSON.parse(fetchMock.mock.calls[2]![1]!.body as string)).toEqual({ password: 'right' });
  });

  it('goes back to the sign-in screen when any API call answers 401 unauthenticated', async () => {
    fetchMock.mockResolvedValueOnce(json(200, { authenticated: true }));
    render(<AuthGate>app content</AuthGate>);
    expect(await screen.findByText('app content')).toBeTruthy();

    fetchMock.mockResolvedValueOnce(json(401, unauthenticated));
    await act(async () => {
      await requestJson('/agents/agents').catch(() => undefined);
    });
    await waitFor(() => expect(screen.getByLabelText('Access password')).toBeTruthy());
    expect(screen.getByRole('alert').textContent).toBe('Your session ended. Sign in again.');
  });

  describe('sign-in link (#access=)', () => {
    it('signs in from the fragment, decodes it, and removes it from the address bar', async () => {
      window.history.replaceState(null, '', '/c/abc?x=1#access=pa%2Bss%2Fw0rd%3D');
      fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
      render(<AuthGate>app content</AuthGate>);

      expect(window.location.hash).toBe(''); // gone before the request returns
      expect(window.location.pathname + window.location.search).toBe('/c/abc?x=1'); // deep link kept
      expect(await screen.findByText('app content')).toBeTruthy();
      expect(fetchMock).toHaveBeenCalledTimes(1);
      expect(fetchMock.mock.calls[0]![0]).toBe('/api/auth/login');
      expect(JSON.parse(fetchMock.mock.calls[0]![1]!.body as string)).toEqual({ password: 'pa+ss/w0rd=' });
    });

    it('shows the sign-in screen with a clear error for a wrong link', async () => {
      window.history.replaceState(null, '', '/#access=wrong');
      fetchMock
        .mockResolvedValueOnce(
          json(401, { error: { code: 'invalid_password', message: 'x', retryable: false } }),
        )
        .mockResolvedValueOnce(json(200, { authenticated: false }));
      render(<AuthGate>app content</AuthGate>);

      expect((await screen.findByRole('alert')).textContent).toBe(
        "That sign-in link's password isn't right.",
      );
      expect(screen.queryByText('app content')).toBeNull();
      expect(window.location.hash).toBe('');
    });

    it('keeps a still-valid session when the link is wrong', async () => {
      window.history.replaceState(null, '', '/#access=wrong');
      fetchMock
        .mockResolvedValueOnce(
          json(401, { error: { code: 'invalid_password', message: 'x', retryable: false } }),
        )
        .mockResolvedValueOnce(json(200, { authenticated: true }));
      render(<AuthGate>app content</AuthGate>);
      expect(await screen.findByText('app content')).toBeTruthy();
    });

    it('a second check while the link sign-in runs waits for it (StrictMode double effect)', async () => {
      window.history.replaceState(null, '', '/#access=right');
      fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
      const { check } = useAuthStore.getState();
      await Promise.all([check(), check()]);
      expect(fetchMock).toHaveBeenCalledTimes(1); // no racing session check
      expect(useAuthStore.getState().status).toBe('signed_in');
    });
  });
});
