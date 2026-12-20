import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { CardRenderer } from '@/features/chat/components/cards/CardRenderer';
import type { Notice, ObligationsResult } from '@/lib/protocol';

// Fixtures follow the `obligations` and `notice_draft` cards and POST /api/notices/{id}/approve in
// codebase/docs/api-contracts.md.
const obligations: ObligationsResult = {
  site: 'NorthRiver',
  vehicle: 'Apex Vega',
  contract: { title: 'Apex Motors Standard Purchase Terms', version: '2024-01' },
  suppliers: [
    { id: 's-bri', name: 'Brightline Stamping' },
    { id: 's-cor', name: 'Corvan Castings' },
  ],
  items: [
    {
      supplier: { id: 's-bri', name: 'Brightline Stamping' },
      obligation: 'Must tell Apex of a supply disruption within 24 hours.',
      clause_no: '7.2',
      heading: 'Notice of supply disruption',
      quote: 'The Supplier shall notify the Buyer within twenty-four hours of any disruption.',
      verified: true,
    },
    {
      supplier: { id: 's-cor', name: 'Corvan Castings' },
      obligation: 'Must offer a recovery plan.',
      clause_no: '9.1',
      heading: 'Recovery plan',
      quote: 'The Supplier shall deliver a written recovery plan within five business days.',
      verified: true,
    },
  ],
  no_clause: [{ topic: 'cover', note: 'The terms have no clause on cover costs.' }],
  dropped_unverified: 2,
};

const notice: Notice = {
  id: 'n-1',
  session_id: 's-1',
  site: 'NorthRiver',
  supplier: { id: 's-bri', name: 'Brightline Stamping' },
  body: 'Dear Brightline Stamping, please confirm your recovery plan.',
  clauses: [{ clause_no: '7.2', heading: 'Notice of supply disruption' }],
  status: 'draft',
  label: 'draft: needs approval',
  approved_at: null,
  created_at: '2026-12-18T10:00:00Z',
};

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

describe('ObligationsCard', () => {
  it('shows each supplier group with clause numbers, quotes, the verified marker, the dropped line and the no-clause block', () => {
    render(<CardRenderer card={{ id: 'c', kind: 'obligations', data: obligations }} />);
    expect(screen.getByTestId('contract-title').textContent).toContain(
      'Apex Motors Standard Purchase Terms · version 2024-01',
    );
    const groups = screen.getAllByTestId('supplier-group');
    expect(groups).toHaveLength(2);
    const first = within(groups[0]);
    expect(first.getByText('Brightline Stamping')).toBeTruthy();
    expect(first.getByText('Clause 7.2 · Notice of supply disruption')).toBeTruthy();
    expect(groups[0].querySelector('blockquote')?.textContent).toContain('within twenty-four hours');
    expect(first.getByTestId('verified').textContent).toContain('Verified against the terms');
    expect(screen.getByText('Clause 9.1 · Recovery plan')).toBeTruthy();
    expect(screen.getByTestId('dropped-note').textContent).toBe(
      '2 claims not shown: could not be matched to the terms text',
    );
    const none = within(screen.getByTestId('no-clause'));
    expect(none.getByText('No clause covers this')).toBeTruthy();
    expect(none.getByText(/no clause on cover costs/)).toBeTruthy();
  });

  it('renders a trimmed result with only items, and no dropped line when none were dropped', () => {
    render(
      <CardRenderer
        card={{
          id: 'c',
          kind: 'obligations',
          data: {
            items: [
              {
                supplier: { name: 'Brightline Stamping' },
                obligation: 'Notify.',
                clause_no: '7.2',
                quote: 'The Supplier shall notify the Buyer.',
              },
            ],
          },
        }}
      />,
    );
    expect(screen.getByText('Clause 7.2')).toBeTruthy();
    expect(screen.queryByTestId('dropped-note')).toBeNull();
    expect(screen.queryByTestId('no-clause')).toBeNull();
  });
});

describe('NoticeDraftCard', () => {
  const fetchMock = vi.fn<typeof fetch>();
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal('fetch', fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  const renderCard = () => render(<CardRenderer card={{ id: 'c', kind: 'notice_draft', data: notice }} />);

  it('shows the draft badge, supplier, body and cited clauses, and nothing that sends', () => {
    renderCard();
    expect(screen.getByTestId('notice-status').textContent).toBe('Draft: needs approval');
    expect(screen.getByText('Brightline Stamping · NorthRiver')).toBeTruthy();
    expect(screen.getByTestId('notice-body').textContent).toContain('please confirm your recovery plan');
    expect(screen.getByTestId('notice-clauses').textContent).toContain(
      'Clause 7.2 · Notice of supply disruption',
    );
    expect(screen.getByText('Line Down only drafts notices; nothing is sent.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /send/i })).toBeNull();
    expect(screen.queryByText(/send now/i)).toBeNull();
    expect(screen.queryByLabelText(/send/i)).toBeNull();
  });

  it('calls the approve route once and switches to approved with the button gone', async () => {
    fetchMock.mockResolvedValue(
      json(200, { ...notice, status: 'approved', label: 'approved: not sent', approved_at: 'now' }),
    );
    renderCard();
    fireEvent.click(screen.getByRole('button', { name: 'Approve' }));
    await waitFor(() => expect(screen.getByTestId('notice-status').textContent).toBe('Approved: not sent'));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe('/api/notices/n-1/approve');
    expect((fetchMock.mock.calls[0][1] as RequestInit).method).toBe('POST');
    expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull();
    expect(screen.queryByRole('button', { name: /send/i })).toBeNull();
  });

  it('shows 409 already_approved as approved', async () => {
    fetchMock.mockResolvedValue(
      json(409, { error: { code: 'already_approved', message: 'Already approved', retryable: false } }),
    );
    renderCard();
    fireEvent.click(screen.getByRole('button', { name: 'Approve' }));
    await waitFor(() => expect(screen.getByTestId('notice-status').textContent).toBe('Approved: not sent'));
    expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull();
    expect(screen.queryByTestId('notice-error')).toBeNull();
  });

  it('shows a retry message on another error and keeps the button', async () => {
    fetchMock.mockResolvedValue(json(500, { error: { code: 'internal', message: 'boom', retryable: true } }));
    renderCard();
    fireEvent.click(screen.getByRole('button', { name: 'Approve' }));
    await waitFor(() => expect(screen.getByTestId('notice-error').textContent).toContain('try again'));
    expect(screen.getByTestId('notice-status').textContent).toBe('Draft: needs approval');
    expect(screen.getByRole('button', { name: 'Approve' })).toBeTruthy();
  });
});
