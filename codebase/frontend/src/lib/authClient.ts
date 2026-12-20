import { config } from './config';
import { requestJson } from './http';

/**
 * Shared-password sign-in (docs/api-contracts.md, "Authentication"). The session lives in an HttpOnly cookie that the
 * browser sends with every same-origin request, so no token is ever handled here.
 */
export async function getAuthSession(): Promise<boolean> {
  const res = await requestJson<{ authenticated: boolean }>(`${config.apiBase}/auth/session`);
  return res.authenticated;
}

export function login(password: string): Promise<void> {
  return requestJson<void>(`${config.apiBase}/auth/login`, { method: 'POST', body: { password } });
}

export function logout(): Promise<void> {
  return requestJson<void>(`${config.apiBase}/auth/logout`, { method: 'POST' });
}
