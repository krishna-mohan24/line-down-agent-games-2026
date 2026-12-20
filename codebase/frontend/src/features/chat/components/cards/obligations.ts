import type { ObligationItem, ObligationsResult } from '@/lib/protocol';

/** An obligations card is shown only when its data has a list of items (a trimmed result still renders). */
export function isObligationsResult(data: unknown): data is ObligationsResult {
  return typeof data === 'object' && data !== null && Array.isArray((data as { items?: unknown }).items);
}

/** A notice draft card is shown only when the data is a notice: an id and a body. */
export function isNoticeDraft(data: unknown): boolean {
  if (typeof data !== 'object' || data === null) return false;
  const d = data as { id?: unknown; body?: unknown };
  return typeof d.id === 'string' && d.id !== '' && typeof d.body === 'string';
}

export interface SupplierGroup {
  key: string;
  name: string;
  items: ObligationItem[];
}

/** Items grouped per supplier: suppliers named in `suppliers` first (in order, even with no items), then any others. */
export function groupBySupplier(data: ObligationsResult): SupplierGroup[] {
  const groups = new Map<string, SupplierGroup>();
  const keyOf = (s: { id?: string; name: string }) => s.id ?? s.name;
  for (const s of data.suppliers ?? []) groups.set(keyOf(s), { key: keyOf(s), name: s.name, items: [] });
  for (const item of data.items) {
    const supplier = item.supplier ?? { name: 'Supplier' };
    const key = keyOf(supplier);
    const group = groups.get(key) ?? { key, name: supplier.name, items: [] };
    group.items.push(item);
    groups.set(key, group);
  }
  return [...groups.values()];
}

export function droppedLine(n: number | undefined): string | null {
  if (!n || n <= 0) return null;
  return `${n} ${n === 1 ? 'claim' : 'claims'} not shown: could not be matched to the terms text`;
}
