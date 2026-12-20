import { config } from './config';
import { errorFromResponse, HttpError, requestJson } from './http';
import type {
  ActivityPage,
  DecisionRequestItem,
  DecisionResponse,
  FeedbackRequest,
  Notice,
  UnknownsPage,
  UploadedDocument,
} from './protocol';

/** POST /api/feedback → 201 {id}. */
export function postFeedback(body: FeedbackRequest): Promise<{ id: string }> {
  return requestJson<{ id: string }>(`${config.apiBase}/feedback`, { method: 'POST', body });
}

/**
 * POST /api/documents (multipart, field `file`) → the stored document. A 422 (unsupported file, too large, too many
 * pages, empty) becomes an HttpError carrying the server's message verbatim (F8).
 */
export async function uploadDocument(file: File, signal?: AbortSignal): Promise<UploadedDocument> {
  const form = new FormData();
  form.append('file', file, file.name);
  let res: Response;
  try {
    res = await fetch(`${config.apiBase}/documents`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
      body: form,
      signal: signal ?? AbortSignal.timeout(120_000),
    });
  } catch (e) {
    const timedOut = e instanceof DOMException && e.name === 'TimeoutError';
    throw new HttpError(
      0,
      timedOut ? 'timeout' : 'network',
      timedOut ? 'The upload timed out' : 'Connection lost',
      true,
    );
  }
  if (!res.ok) throw await errorFromResponse(res);
  return (await res.json()) as UploadedDocument;
}

/** GET /api/documents/{id}/pages/{n}: page n (1-based) as PNG. */
export function documentPageUrl(documentId: string, n: number): string {
  return `${config.apiBase}/documents/${encodeURIComponent(documentId)}/pages/${n}`;
}

/**
 * POST /api/notices/{id}/approve → the notice with status `approved`. A person's approval only: nothing is sent.
 * A second approval is a 409 `already_approved` HttpError.
 */
export function approveNotice(id: string): Promise<Notice> {
  return requestJson<Notice>(`${config.apiBase}/notices/${encodeURIComponent(id)}/approve`, {
    method: 'POST',
  });
}

/**
 * POST /api/proposals/decisions → one result per item. Only a person's click calls this (ADR 007): the agent has no
 * tool for it. A 422 is a malformed body; every other outcome is a per-item result.
 */
export function decideProposals(decidedBy: string, items: DecisionRequestItem[]): Promise<DecisionResponse> {
  return requestJson<DecisionResponse>(`${config.apiBase}/proposals/decisions`, {
    method: 'POST',
    body: { decided_by: decidedBy, items },
  });
}

function unknownsQuery(site: string, vehicle: string | null | undefined, extra: Record<string, number> = {}) {
  const params = new URLSearchParams({ site });
  if (vehicle) params.set('vehicle', vehicle);
  for (const [k, v] of Object.entries(extra)) params.set(k, String(v));
  return params.toString();
}

/** GET /api/graph/unknowns: a page of every supplier with no upstream records, in the shortlist's order. */
export function getUnknowns(
  site: string,
  vehicle: string | null | undefined,
  offset: number,
  limit = 25,
): Promise<UnknownsPage> {
  return requestJson<UnknownsPage>(
    `${config.apiBase}/graph/unknowns?${unknownsQuery(site, vehicle, { offset, limit })}`,
  );
}

/** GET /api/graph/unknowns/export: the full list as CSV text. */
export async function getUnknownsCsv(site: string, vehicle: string | null | undefined): Promise<string> {
  let res: Response;
  try {
    res = await fetch(`${config.apiBase}/graph/unknowns/export?${unknownsQuery(site, vehicle)}`, {
      headers: { Accept: 'text/csv' },
      signal: AbortSignal.timeout(60_000),
    });
  } catch {
    throw new HttpError(0, 'network', 'Connection lost', true);
  }
  if (!res.ok) throw await errorFromResponse(res);
  return res.text();
}

/** GET /api/activity: the session's model calls (oldest first, up to `limit`) with totals over all of them. */
export function getActivity(sessionId: string, limit = 200): Promise<ActivityPage> {
  const query = new URLSearchParams({ session_id: sessionId, limit: String(limit) });
  return requestJson<ActivityPage>(`${config.apiBase}/activity?${query}`);
}
