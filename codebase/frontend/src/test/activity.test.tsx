import { render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  ActivityPanel,
  formatCost,
  formatTime,
  purposeLabel,
} from '@/features/chat/components/ActivityPanel';
import type { ActivityPage } from '@/lib/protocol';

// Fixture follows GET /api/activity in codebase/docs/api-contracts.md: a typed and a handwritten upload, then a question.
const call = (over: Partial<ActivityPage['items'][number]>): ActivityPage['items'][number] => ({
  id: 'c1',
  message_id: 'm1',
  purpose: 'doc_extract',
  model: 'gemini-3.5-flash',
  route: 'typed',
  reason: 'The document contains clearly printed typed text.',
  escalated: false,
  input_tokens: 1000,
  output_tokens: 200,
  latency_ms: 3000,
  cost_usd: 0.0012,
  baseline_cost_usd: 0.0064,
  created_at: '2026-12-18T10:00:00Z',
  ...over,
});

const page: ActivityPage = {
  items: [
    call({ id: 'c1', purpose: 'doc_triage', model: 'gemini-3.5-flash-lite', route: 'light' }),
    call({ id: 'c2' }),
    call({
      id: 'c3',
      model: 'gemini-3.1-pro-preview',
      route: 'handwritten',
      reason: 'Handwriting: sent to the strong model.',
      latency_ms: 9000,
      cost_usd: 0.0072,
      baseline_cost_usd: 0.0072,
    }),
    call({
      id: 'c4',
      purpose: 'orchestrator',
      route: 'agent',
      reason: 'pick the tools and write the answer',
    }),
  ],
  totals: {
    calls: 4,
    input_tokens: 4000,
    output_tokens: 800,
    latency_ms: 18000,
    cost_usd: 0.0108,
    baseline_cost_usd: 0.0272,
    saving_usd: 0.0164,
    saving_pct: 60.3,
    estimated: true,
  },
  next_cursor: null,
};

function mockFetch(body: unknown, status = 200) {
  const fn = vi.fn(async () => new Response(JSON.stringify(body), { status }));
  vi.stubGlobal('fetch', fn);
  return fn;
}

describe('ActivityPanel', () => {
  beforeEach(() => vi.unstubAllGlobals());
  afterEach(() => vi.unstubAllGlobals());

  it('lists each call with its model, route, reason, time and cost (AC1) and the routing per BR10 (AC3)', async () => {
    mockFetch(page);
    render(<ActivityPanel open sessionId="s-1" refreshKey={false} onClose={() => {}} />);
    const rows = await screen.findAllByTestId('activity-call');
    expect(rows).toHaveLength(4);
    const hand = rows[2]!;
    expect(within(hand).getByText('gemini-3.1-pro-preview')).toBeTruthy();
    expect(within(hand).getByText('handwritten')).toBeTruthy();
    expect(within(hand).getByText('Handwriting: sent to the strong model.')).toBeTruthy();
    expect(within(hand).getByText(/9\.0 s · \$0\.0072/)).toBeTruthy();
    expect(within(rows[1]!).getByText('gemini-3.5-flash')).toBeTruthy();
    expect(within(rows[1]!).getByText('typed')).toBeTruthy();
  });

  it('shows the totals next to the same calls on the strong model, and the saving (AC2)', async () => {
    mockFetch(page);
    render(<ActivityPanel open sessionId="s-1" refreshKey={false} onClose={() => {}} />);
    const totals = await screen.findByRole('region', { name: 'Totals' });
    expect(within(totals).getByText('$0.0108')).toBeTruthy();
    expect(within(totals).getByText('$0.0272')).toBeTruthy();
    expect(within(totals).getByText('18.0 s')).toBeTruthy();
    expect(within(totals).getByText(/60\.3%/)).toBeTruthy();
    expect(within(totals).getByText(/Estimates from list prices/)).toBeTruthy();
  });

  it('marks an escalated call and shows a dash when there is no baseline', async () => {
    const body: ActivityPage = {
      ...page,
      items: [call({ escalated: true })],
      totals: { ...page.totals, calls: 1, baseline_cost_usd: 0, saving_pct: null, saving_usd: 0 },
    };
    mockFetch(body);
    render(<ActivityPanel open sessionId="s-1" refreshKey={false} onClose={() => {}} />);
    expect(await screen.findByText('escalated')).toBeTruthy();
    expect(within(screen.getByRole('region', { name: 'Totals' })).getByText('—')).toBeTruthy();
  });

  it('asks for a question first when there is no session, and fetches nothing', () => {
    const fn = mockFetch(page);
    render(<ActivityPanel open sessionId={null} refreshKey={false} onClose={() => {}} />);
    expect(screen.getByText(/Ask a question first/)).toBeTruthy();
    expect(fn).not.toHaveBeenCalled();
  });

  it('says so when no calls are recorded, and shows the error when the request fails', async () => {
    mockFetch({ ...page, items: [], totals: { ...page.totals, calls: 0 } });
    const { unmount } = render(<ActivityPanel open sessionId="s-1" refreshKey={false} onClose={() => {}} />);
    expect(await screen.findByText(/No model calls recorded/)).toBeTruthy();
    unmount();

    mockFetch({ error: { code: 'unavailable', message: 'Backend down', retryable: true } }, 503);
    render(<ActivityPanel open sessionId="s-1" refreshKey={false} onClose={() => {}} />);
    expect(await screen.findByRole('alert')).toBeTruthy();
  });

  it('loads again when a turn finishes', async () => {
    const fn = mockFetch(page);
    const { rerender } = render(<ActivityPanel open sessionId="s-1" refreshKey onClose={() => {}} />);
    await screen.findAllByTestId('activity-call');
    rerender(<ActivityPanel open sessionId="s-1" refreshKey={false} onClose={() => {}} />);
    await waitFor(() => expect(fn).toHaveBeenCalledTimes(2));
  });

  it('formats purposes, costs and times', () => {
    expect(purposeLabel('doc_extract')).toBe('Read the page for supplier links');
    expect(purposeLabel('new_thing')).toBe('new thing');
    expect(formatCost(0)).toBe('$0');
    expect(formatCost(0.0012)).toBe('$0.0012');
    expect(formatCost(0.5)).toBe('$0.500');
    expect(formatTime(1250)).toBe('1.3 s');
  });
});
