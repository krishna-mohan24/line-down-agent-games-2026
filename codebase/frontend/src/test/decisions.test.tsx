import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { CardRenderer } from '@/features/chat/components/cards/CardRenderer';
import type { DecisionResponse, LinkProposal, LinkProposalsResult } from '@/lib/protocol';

// POST /api/proposals/decisions in codebase/docs/api-contracts.md. Only a person's click reaches it.
const base = {
  page_no: 1,
  kind: 'supplies',
  src_id: null,
  dst_id: 'c-bri',
  evidence_quote: 'quote',
  evidence_box: null,
};

const proposals: LinkProposal[] = [
  { ...base, id: 'p-1', src_raw: 'NorthRiver Aluminum', dst_raw: 'Brightline Stamping', status: 'proposed' },
  { ...base, id: 'p-2', src_raw: 'NorthRiver Aluminum', dst_raw: 'Brightline Stamping', status: 'proposed' },
  {
    ...base,
    id: 'p-3',
    src_id: 'c-hal',
    dst_id: 'c-cor',
    src_raw: 'Halvorsen Glass',
    dst_raw: 'Corvan Castings',
    part_raw: 'bracket',
    status: 'needs_clarification',
    candidates: [
      { id: 'part-a', name: 'Cross-member bracket', kind: 'part' },
      { id: 'part-b', name: 'Hood bracket', kind: 'part' },
    ],
  },
];

const data: LinkProposalsResult = {
  document_id: 'doc-1',
  filename: 'trace.pdf',
  pages: [],
  items: proposals,
};

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

const reply = (items: DecisionResponse['items']): Response => json(200, { items, counts: {} });

describe('decisions on the link_proposals card', () => {
  const fetchMock = vi.fn<typeof fetch>();
  const onSend = vi.fn<(t: string) => void>();
  beforeEach(() => {
    localStorage.clear();
    fetchMock.mockReset();
    onSend.mockReset();
    vi.stubGlobal('fetch', fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  const renderCard = () =>
    render(<CardRenderer card={{ id: 'c', kind: 'link_proposals', data }} onSend={onSend} />);
  const typeName = (name = 'Dana Reyes') =>
    fireEvent.change(screen.getByLabelText('Your name'), { target: { value: name } });
  const body = (call = 0) => JSON.parse((fetchMock.mock.calls[call][1] as RequestInit).body as string);

  it('keeps every button off until a name is typed, and keeps the name for next time', () => {
    renderCard();
    expect(screen.getByRole('button', { name: 'Approve link 1' })).toHaveProperty('disabled', true);
    expect(screen.getByRole('button', { name: /Approve all ready/ })).toHaveProperty('disabled', true);
    typeName();
    expect(screen.getByRole('button', { name: 'Approve link 1' })).toHaveProperty('disabled', false);
    expect(localStorage.getItem('ma-approver-name')).toBe('Dana Reyes');
  });

  it('approves all ready links in one call and leaves the unclear one out', async () => {
    fetchMock.mockResolvedValue(
      reply([
        { proposal_id: 'p-1', result: 'approved', created_nodes: ['NorthRiver Aluminum'] },
        { proposal_id: 'p-2', result: 'approved' },
      ]),
    );
    renderCard();
    typeName();
    fireEvent.click(screen.getByRole('button', { name: 'Approve all ready (2)' }));
    await waitFor(() => expect(screen.getAllByTestId('decision-result')).toHaveLength(2));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe('/api/proposals/decisions');
    expect(body()).toEqual({
      decided_by: 'Dana Reyes',
      items: [
        { proposal_id: 'p-1', decision: 'approve' },
        { proposal_id: 'p-2', decision: 'approve' },
      ],
    });
    expect(screen.getAllByTestId('decision-result')[0].textContent).toContain('Added to the map as a site');
    // The unclear link is still open, so no follow-up turn yet.
    expect(onSend).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Check the exposure again' })).toBeTruthy();
  });

  it('shows the new-to-the-map badge before approval', () => {
    renderCard();
    expect(screen.getAllByTestId('new-to-map')[0].textContent).toContain('NorthRiver Aluminum');
  });

  it('gates Approve on a chosen part for an unclear link, and sends that part', async () => {
    fetchMock.mockResolvedValue(reply([{ proposal_id: 'p-3', result: 'approved' }]));
    renderCard();
    typeName();
    const approve = screen.getByRole('button', { name: 'Approve link 3' });
    expect(approve).toHaveProperty('disabled', true);
    expect(screen.getAllByRole('radio').map((r) => r.textContent)).toEqual([
      'Cross-member bracket',
      'Hood bracket',
    ]);
    fireEvent.click(screen.getByRole('radio', { name: 'Hood bracket' }));
    expect(approve).toHaveProperty('disabled', false);
    fireEvent.click(approve);
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(body().items).toEqual([
      { proposal_id: 'p-3', decision: 'approve', resolution: { part_id: 'part-b' } },
    ]);
  });

  it('sends upstream_complete only when the box is ticked, and only on an approval', async () => {
    fetchMock.mockResolvedValue(reply([{ proposal_id: 'p-1', result: 'approved' }]));
    renderCard();
    typeName();
    const tick = screen.getByLabelText("This document lists all of Brightline Stamping's suppliers");
    expect((tick as HTMLInputElement).checked).toBe(false); // off by default (C3)
    fireEvent.click(screen.getByRole('button', { name: 'Approve link 1' }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    expect(body(0).items[0]).not.toHaveProperty('upstream_complete');

    fetchMock.mockResolvedValue(reply([{ proposal_id: 'p-2', result: 'approved' }]));
    // The box moves to the next open link into the same company once the first is decided.
    fireEvent.click(screen.getByLabelText("This document lists all of Brightline Stamping's suppliers"));
    fireEvent.click(screen.getByRole('button', { name: 'Approve link 2' }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(body(1).items[0]).toEqual({ proposal_id: 'p-2', decision: 'approve', upstream_complete: true });
  });

  it('rejects one link without a part choice and records it as rejected', async () => {
    fetchMock.mockResolvedValue(reply([{ proposal_id: 'p-3', result: 'rejected' }]));
    renderCard();
    typeName();
    fireEvent.click(screen.getByRole('button', { name: 'Reject link 3' }));
    await waitFor(() => expect(screen.getByTestId('decision-result').textContent).toContain('Rejected'));
    expect(body().items).toEqual([{ proposal_id: 'p-3', decision: 'reject' }]);
  });

  it('sends one follow-up turn once nothing is left open', async () => {
    fetchMock
      .mockResolvedValueOnce(
        reply([
          { proposal_id: 'p-1', result: 'approved' },
          { proposal_id: 'p-2', result: 'approved' },
        ]),
      )
      .mockResolvedValueOnce(reply([{ proposal_id: 'p-3', result: 'rejected' }]));
    renderCard();
    typeName();
    fireEvent.click(screen.getByRole('button', { name: /Approve all ready/ }));
    await waitFor(() => expect(screen.getAllByTestId('decision-result')).toHaveLength(2));
    expect(onSend).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Reject link 3' }));
    await waitFor(() => expect(onSend).toHaveBeenCalledTimes(1));
    expect(onSend).toHaveBeenCalledWith(
      'I approved 2 links and rejected 1 link from trace.pdf. Check the exposure again.',
    );
    expect(screen.queryByRole('button', { name: 'Check the exposure again' })).toBeNull();
    expect(screen.queryByTestId('decision-bar')).toBeNull();
  });

  it('keeps a link open with a message when the server needs a resolution', async () => {
    fetchMock.mockResolvedValue(reply([{ proposal_id: 'p-3', result: 'needs_resolution' }]));
    renderCard();
    typeName();
    fireEvent.click(screen.getByRole('radio', { name: 'Hood bracket' }));
    fireEvent.click(screen.getByRole('button', { name: 'Approve link 3' }));
    await waitFor(() => expect(screen.getByTestId('decision-note').textContent).toContain('Choose the part'));
    expect(screen.getByRole('button', { name: 'Approve link 3' })).toBeTruthy();
    expect(onSend).not.toHaveBeenCalled();
  });

  it('shows already_decided as decided and does not count it', async () => {
    fetchMock.mockResolvedValue(
      reply([{ proposal_id: 'p-1', result: 'already_decided', status: 'rejected' }]),
    );
    renderCard();
    typeName();
    fireEvent.click(screen.getByRole('button', { name: 'Approve link 1' }));
    await waitFor(() =>
      expect(screen.getByTestId('decision-result').textContent).toContain('Already decided'),
    );
    const first = screen.getAllByTestId('proposal')[0];
    expect(within(first).getByText('Rejected')).toBeTruthy();
  });

  it('leaves the card unchanged on a network error and lets the person retry', async () => {
    fetchMock.mockRejectedValue(new TypeError('offline'));
    renderCard();
    typeName();
    fireEvent.click(screen.getByRole('button', { name: 'Approve link 1' }));
    await waitFor(() => expect(screen.getByTestId('decision-error').textContent).toContain('try again'));
    expect(screen.getByRole('button', { name: 'Approve link 1' })).toHaveProperty('disabled', false);
    expect(screen.queryByTestId('decision-result')).toBeNull();
    expect(onSend).not.toHaveBeenCalled();
  });
});
