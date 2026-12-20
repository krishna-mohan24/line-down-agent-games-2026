import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { RunwayResult } from '@/lib/protocol';
import { CardRenderer } from '@/features/chat/components/cards/CardRenderer';
import { formatUsd, missingText } from '@/features/chat/components/cards/runway';

// Fixtures follow GET /api/erp/runway in codebase/docs/api-contracts.md (the runway card's data) and the
// confirmed sample values in product.md (hood 6.0 days, cross-member 7.0 days, line 6.0, $210M per week).
const full: RunwayResult = {
  vehicle: 'T1 pickup',
  site: 'NorthRiver',
  unit: 'production_days',
  parts: [
    {
      part: 'Aluminum hood',
      part_ref: 'AL-HOOD-T1',
      on_hand: 4200,
      daily_usage: 840,
      in_transit_counted: [{ qty: 840, eta_day: 2 }],
      in_transit_excluded: [{ qty: 1680, eta_day: 9 }],
      days: 6.0,
      missing: [],
    },
    {
      part: 'Aluminum cross-member',
      part_ref: 'AL-XMEM-T1',
      on_hand: 5880,
      daily_usage: 840,
      in_transit_counted: [],
      in_transit_excluded: [],
      days: 7.0,
      missing: [],
    },
  ],
  line: { name: 'Dearborn', days: 6.0, limiting_part: 'Aluminum hood' },
  revenue_weekly_usd: 210000000,
  revenue_counted_once: true,
  excludes: 'supplier-held stock',
  note: null,
};

const missingStock: RunwayResult = {
  ...full,
  parts: [
    full.parts[0],
    {
      ...full.parts[1],
      on_hand: null,
      days: null,
      missing: ['on_hand'],
    },
  ],
};

const noExposure: RunwayResult = {
  vehicle: 'C3 crossover',
  site: 'NorthRiver',
  unit: 'production_days',
  parts: [],
  line: null,
  revenue_weekly_usd: null,
  revenue_counted_once: true,
  excludes: 'supplier-held stock',
  note: 'no confirmed exposure',
};

const render_ = (data: RunwayResult) =>
  render(<CardRenderer card={{ id: 'call-r', kind: 'runway', data }} />);

describe('RunwayCard', () => {
  it('shows the line runway, the limiting part, the per-part inputs, revenue and the exclusion', () => {
    render_(full);
    expect(screen.getByRole('region', { name: 'Production runway' })).toBeTruthy();

    const line = screen.getByTestId('line-runway');
    expect(line.textContent).toContain('6.0 production days');
    expect(line.textContent).toContain('Limited by Aluminum hood');
    expect(screen.getByText(/Dearborn line/)).toBeTruthy();

    const table = screen.getByRole('table');
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((h) => h.textContent),
    ).toEqual([
      'Part',
      'On hand',
      'Daily usage',
      'Shipments counted',
      'Shipments excluded',
      'Runway (production days)',
    ]);
    const hood = within(table)
      .getByRole('rowheader', { name: /Aluminum hood/ })
      .closest('tr')!;
    expect(hood.getAttribute('data-limiting')).toBe('true');
    expect(hood.textContent).toContain('4,200');
    expect(hood.textContent).toContain('840 on day 2');
    expect(hood.textContent).toContain('1,680 on day 9arrives after stock-out');
    expect(screen.getAllByTestId('part-days').map((d) => d.textContent)).toEqual(['6.0', '7.0']);

    expect(screen.getByTestId('revenue').textContent).toBe(
      'Revenue at risk: $210M per week (counted once for the vehicle)',
    );
    expect(screen.getByTestId('runway-excludes').textContent).toBe('Excludes supplier-held stock');
  });

  it('says which input is missing for a part with null days, and shows no number (F4)', () => {
    render_(missingStock);
    const days = screen.getAllByTestId('part-days').map((d) => d.textContent);
    expect(days).toEqual(['6.0', 'No data: missing on-hand stock']);
    expect(days[1]).not.toMatch(/\d/);
  });

  it('shows the no-exposure note instead of numbers', () => {
    render_(noExposure);
    expect(screen.getByTestId('runway-note').textContent).toBe(
      'No confirmed exposure, so no runway to compute.',
    );
    expect(screen.queryByRole('table')).toBeNull();
    expect(screen.queryByTestId('line-runway')).toBeNull();
    expect(screen.queryByTestId('revenue')).toBeNull();
  });

  it('formats weekly revenue compactly', () => {
    expect(formatUsd(210000000)).toBe('$210M');
    expect(formatUsd(120000000)).toBe('$120M');
    expect(formatUsd(1500000000)).toBe('$1.5B');
  });

  it('ignores runway data without a parts list', () => {
    const { container } = render(<CardRenderer card={{ id: 'x', kind: 'runway', data: { line: null } }} />);
    expect(container.innerHTML).toBe('');
  });

  it('hides the revenue line when revenue_weekly_usd is null', () => {
    render_({ ...full, revenue_weekly_usd: null });
    expect(screen.queryByTestId('revenue')).toBeNull();
    expect(screen.getByTestId('line-runway').textContent).toContain('6.0 production days');
  });

  it('shows the note naming the parts left out of the line value under the header', () => {
    const note = 'Aluminum cross-member left out of the line value: missing build rate';
    render_({ ...missingStock, note });
    expect(screen.getByTestId('line-note').textContent).toBe(note);
    expect(screen.queryByTestId('runway-note')).toBeNull();
  });

  it('labels every missing input the backend can name', () => {
    expect(missingText(['on_hand'])).toBe('No data: missing on-hand stock');
    expect(missingText(['build_rate'])).toBe('No data: missing build rate');
    expect(missingText(['qty_per_vehicle'])).toBe('No data: missing quantity per vehicle');
  });
});
