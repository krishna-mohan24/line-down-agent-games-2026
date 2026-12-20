import { useState } from 'react';
import { Icon } from '@/components/ui/Icon';
import { getUnknowns, getUnknownsCsv } from '@/lib/apiClient';
import type { ExposureResult, ExposureUnknown } from '@/lib/protocol';

/** Shown on the card before "show all": the shortlist the backend ranked (BR1c). */
export const SHORTLIST_SIZE = 5;

function runwayText(u: ExposureUnknown): string {
  return typeof u.runway_days === 'number' ? `${u.runway_days} days of runway` : 'no runway data';
}

function Detail({ u }: { u: ExposureUnknown }) {
  if (u.tier == null) return <span className="text-on-surface-variant">: {u.reason}</span>;
  return (
    <span className="text-on-surface-variant">
      {' '}
      · tier {u.tier} · {runwayText(u)}
      {u.single_source ? ' · only supplier of the part' : ''}
    </span>
  );
}

function Row({ u }: { u: ExposureUnknown }) {
  return (
    <li className="flex items-start gap-2 text-sm">
      <Icon name="warning" size={16} className="mt-1 text-error" />
      <span>
        <span className="font-medium text-on-surface">{u.name}</span>
        <Detail u={u} />
      </span>
    </li>
  );
}

/** The shortlist grouped by the tier-1 supplier and the part, keeping the ranked order of the first of each group. */
function groups(items: ExposureUnknown[]): { key: string; label: string | null; items: ExposureUnknown[] }[] {
  const out: { key: string; label: string | null; items: ExposureUnknown[] }[] = [];
  for (const u of items) {
    const key = u.tier == null ? 'none' : `${u.tier1 ?? ''}\u0000${u.part ?? ''}`;
    let g = out.find((x) => x.key === key);
    if (!g) {
      g = {
        key,
        label: u.tier == null ? null : `${u.tier1 ?? 'Unknown supplier'} · ${u.part ?? 'part'}`,
        items: [],
      };
      out.push(g);
    }
    g.items.push(u);
  }
  return out;
}

/** Suppliers with no upstream records: the ranked shortlist, the total, "show all" paging and a CSV export. */
export function UnknownsSection({ data }: { data: ExposureResult }) {
  const shortlist = data.unknowns ?? [];
  const total = data.unknowns_total ?? shortlist.length;
  const site = data.site?.query ?? '';
  const vehicle = data.vehicle?.name ?? null;
  const [all, setAll] = useState<ExposureUnknown[] | null>(null);
  const [next, setNext] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (shortlist.length === 0) return null;
  const partial = total > shortlist.length;

  async function load(offset: number) {
    setBusy(true);
    setError(null);
    try {
      const page = await getUnknowns(site, vehicle, offset);
      setAll((prev) => (offset === 0 ? page.items : [...(prev ?? []), ...page.items]));
      setNext(page.next_offset);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load the list');
    } finally {
      setBusy(false);
    }
  }

  async function exportCsv() {
    setError(null);
    try {
      const text = await getUnknownsCsv(site, vehicle);
      const url = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = 'suppliers-without-records.csv';
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not export the list');
    }
  }

  return (
    <div className="mt-3">
      <h4 className="text-sm font-semibold text-on-surface">Suppliers without upstream records ({total})</h4>
      {partial && (
        <p className="mt-0.5 text-xs text-on-surface-variant" data-testid="unknowns-note">
          Showing the {shortlist.length} most urgent of {total}, lowest runway first. This is not the complete
          list.
        </p>
      )}
      {all === null ? (
        <div className="mt-1.5 space-y-2" data-testid="unknowns">
          {groups(shortlist).map((g) => (
            <div key={g.key}>
              {g.label && <p className="text-xs font-medium text-on-surface-variant">{g.label}</p>}
              <ul className="space-y-1">
                {g.items.map((u, i) => (
                  <Row key={u.id ?? `${u.name}-${i}`} u={u} />
                ))}
              </ul>
            </div>
          ))}
        </div>
      ) : (
        <ul className="mt-1.5 space-y-1" data-testid="unknowns-all">
          {all.map((u, i) => (
            <Row key={u.id ?? `${u.name}-${i}`} u={u} />
          ))}
        </ul>
      )}
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {partial && all === null && (
          <button
            type="button"
            className="rounded-control border border-outline-variant px-2 py-1 text-xs text-on-surface hover:bg-surface-container disabled:opacity-60"
            disabled={busy}
            onClick={() => void load(0)}
          >
            Show all {total}
          </button>
        )}
        {all !== null && next !== null && (
          <button
            type="button"
            className="rounded-control border border-outline-variant px-2 py-1 text-xs text-on-surface hover:bg-surface-container disabled:opacity-60"
            disabled={busy}
            onClick={() => void load(next)}
          >
            Show more ({total - all.length} left)
          </button>
        )}
        {partial && (
          <button
            type="button"
            className="rounded-control border border-outline-variant px-2 py-1 text-xs text-on-surface hover:bg-surface-container"
            onClick={() => void exportCsv()}
          >
            Export CSV
          </button>
        )}
        {error && (
          <span role="alert" className="text-xs text-error">
            {error}
          </span>
        )}
      </div>
    </div>
  );
}
