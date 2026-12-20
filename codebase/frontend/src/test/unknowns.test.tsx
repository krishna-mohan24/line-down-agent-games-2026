import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { CardRenderer } from '@/features/chat/components/cards/CardRenderer';
import type { ExposureResult, ExposureUnknown } from '@/lib/protocol';

const make = (n: number, from = 0): ExposureUnknown[] =>
  Array.from({ length: n }, (_, i) => ({
    id: `u${from + i}`,
    name: `Supplier ${String(from + i).padStart(2, '0')}`,
    reason: 'no upstream records',
    tier: i % 2 === 0 ? 1 : 2,
    tier1: `Tier-one ${(from + i) % 2}`,
    part: `Part ${(from + i) % 2}`,
    runway_days: from + i === 0 ? null : from + i + 0.5,
    single_source: from + i === 1,
  }));

const result = (shortlist: ExposureUnknown[], total: number): ExposureResult => ({
  site: { query: 'Site Q', id: null, name: null },
  vehicle: { id: 'v1', name: 'Vehicle V' },
  verdict: 'cannot_rule_out',
  paths: [],
  unknowns: shortlist,
  unknowns_total: total,
  checked_vehicles: [{ id: 'v1', name: 'Vehicle V', verdict: 'cannot_rule_out' }],
});

const json = (body: unknown) =>
  new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });

describe('suppliers without upstream records (BL-009)', () => {
  const fetchMock = vi.fn<typeof fetch>();
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal('fetch', fetchMock);
  });
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  const show = (data: ExposureResult) => render(<CardRenderer card={{ id: 'c', kind: 'exposure', data }} />);

  it('shows 2 suppliers with no note, no "show all" and no export', () => {
    show(result(make(2), 2));
    expect(screen.getByText('Suppliers without upstream records (2)')).toBeTruthy();
    expect(screen.queryByTestId('unknowns-note')).toBeNull();
    expect(screen.queryByRole('button', { name: /Show all/ })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Export CSV' })).toBeNull();
  });

  it('shows exactly 5 with no "show all" either', () => {
    show(result(make(5), 5));
    expect(within(screen.getByTestId('unknowns')).getAllByRole('listitem')).toHaveLength(5);
    expect(screen.queryByRole('button', { name: /Show all/ })).toBeNull();
  });

  it('with 40, says the 5 are not the complete list, groups them and shows runway and tier', () => {
    show(result(make(5), 40));
    expect(screen.getByText('Suppliers without upstream records (40)')).toBeTruthy();
    expect(screen.getByTestId('unknowns-note').textContent).toContain('5 most urgent of 40');
    expect(screen.getByTestId('unknowns-note').textContent).toContain('not the complete list');
    const list = screen.getByTestId('unknowns');
    expect(list.textContent).toContain('Tier-one 0 · Part 0');
    expect(list.textContent).toContain('Tier-one 1 · Part 1');
    expect(list.textContent).toContain('no runway data');
    expect(list.textContent).toContain('1.5 days of runway');
    expect(list.textContent).toContain('only supplier of the part');
    expect(screen.getByRole('button', { name: 'Show all 40' })).toBeTruthy();
  });

  it('pages through the rest 25 at a time from the API', async () => {
    fetchMock
      .mockResolvedValueOnce(json({ total: 40, offset: 0, items: make(25), next_offset: 25 }))
      .mockResolvedValueOnce(json({ total: 40, offset: 25, items: make(15, 25), next_offset: null }));
    show(result(make(5), 40));
    fireEvent.click(screen.getByRole('button', { name: 'Show all 40' }));
    await waitFor(() => expect(screen.getByTestId('unknowns-all')).toBeTruthy());
    expect(fetchMock.mock.calls[0][0]).toBe(
      '/api/graph/unknowns?site=Site+Q&vehicle=Vehicle+V&offset=0&limit=25',
    );
    expect(within(screen.getByTestId('unknowns-all')).getAllByRole('listitem')).toHaveLength(25);
    fireEvent.click(screen.getByRole('button', { name: 'Show more (15 left)' }));
    await waitFor(() =>
      expect(within(screen.getByTestId('unknowns-all')).getAllByRole('listitem')).toHaveLength(40),
    );
    expect(fetchMock.mock.calls[1][0]).toContain('offset=25');
    expect(screen.queryByRole('button', { name: /Show more/ })).toBeNull();
  });

  it('exports the full list as a CSV file from the API', async () => {
    fetchMock.mockResolvedValueOnce(new Response('name,tier\nSupplier 00,1\n', { status: 200 }));
    const create = vi.fn(() => 'blob:x');
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: create, revokeObjectURL: vi.fn() }));
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    show(result(make(5), 40));
    fireEvent.click(screen.getByRole('button', { name: 'Export CSV' }));
    await waitFor(() => expect(click).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe('/api/graph/unknowns/export?site=Site+Q&vehicle=Vehicle+V');
    click.mockRestore();
  });

  it('shows the error when the list cannot be loaded', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ error: { code: 'boom', message: 'Backend down' } }), { status: 500 }),
    );
    show(result(make(5), 40));
    fireEvent.click(screen.getByRole('button', { name: 'Show all 40' }));
    expect((await screen.findByRole('alert')).textContent).toContain('Backend down');
  });

  it('an older backend without a total shows the list as before', () => {
    const data = result(make(2), 2);
    delete data.unknowns_total;
    show(data);
    expect(screen.getByText('Suppliers without upstream records (2)')).toBeTruthy();
  });
});
