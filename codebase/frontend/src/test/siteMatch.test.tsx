import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { CardRenderer } from '@/features/chat/components/cards/CardRenderer';
import type { ExposureResult } from '@/lib/protocol';

const base: ExposureResult = {
  site: { query: 'Plant Alpha', id: 's1', name: 'Plant Alpha', match: 'exact', candidates: [] },
  vehicle: { id: 'v1', name: 'Vehicle V' },
  verdict: 'cannot_rule_out',
  paths: [],
  unknowns: [{ id: 'u1', name: 'Supplier Two', reason: 'no upstream records' }],
  unknowns_total: 1,
  checked_vehicles: [{ id: 'v1', name: 'Vehicle V', verdict: 'cannot_rule_out' }],
};

const show = (
  site: NonNullable<ExposureResult['site']>,
  verdict: ExposureResult['verdict'] = 'cannot_rule_out',
) => render(<CardRenderer card={{ id: 'c', kind: 'exposure', data: { ...base, site, verdict } }} />);

describe('site match on the exposure card (BL-010)', () => {
  afterEach(cleanup);

  it('shows nothing for an exact match', () => {
    show({ query: 'plant alpha', id: 's1', name: 'Plant Alpha', match: 'exact', candidates: [] });
    expect(screen.queryByTestId('site-match')).toBeNull();
  });

  it('says the site is not in the map and lists the nearest names', () => {
    show({ query: 'Alp', id: null, name: null, match: 'none', candidates: ['Plant Alpha', 'Plant Beta'] });
    const note = screen.getByTestId('site-match');
    expect(note.textContent).toContain('Site not in map');
    expect(note.textContent).toContain('“Alp” isn’t in the supplier map');
    expect(note.textContent).toContain('Nearest: Plant Alpha, Plant Beta.');
    expect(screen.getByText("Can't rule it out")).toBeTruthy(); // the verdict is untouched by the badge
  });

  it('says the site is not in the map with no names to offer', () => {
    show({ query: 'Zzz', id: null, name: null, match: 'none', candidates: [] });
    expect(screen.getByTestId('site-match').textContent).not.toContain('Nearest');
  });

  it('shows both names for a similar match', () => {
    show({
      query: 'Plant Alpa',
      id: 's1',
      name: 'Plant Alpha',
      match: 'similar',
      candidates: ['Plant Beta'],
    });
    const note = screen.getByTestId('site-match');
    expect(note.textContent).toContain('Matched to Plant Alpha');
    expect(note.textContent).toContain('I matched “Plant Alpa” to “Plant Alpha”');
    expect(note.textContent).toContain('Other close names: Plant Beta.');
  });

  it('an older backend with no match field still says an unmapped site is not in the map', () => {
    show({ query: 'Plant X', id: null, name: null });
    expect(screen.getByTestId('site-match').textContent).toContain('Site not in map');
  });

  it('the verdict is the same whatever the badge says', () => {
    show({ query: 'Alp', id: null, name: null, match: 'none', candidates: [] }, 'exposed');
    expect(screen.getByText('Exposed')).toBeTruthy();
  });
});
