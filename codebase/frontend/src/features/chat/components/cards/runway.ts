import type { RunwayResult } from '@/lib/protocol';

/** A runway card is shown only when its data has the response's shape (a parts list). */
export function isRunwayResult(data: unknown): data is RunwayResult {
  return typeof data === 'object' && data !== null && Array.isArray((data as { parts?: unknown }).parts);
}

const UNITS: Record<string, string> = { production_days: 'production days' };

/** "production_days" → "production days"; any other unit is shown with spaces. */
export function unitLabel(unit: string | null | undefined): string {
  if (!unit) return 'production days';
  return UNITS[unit] ?? unit.replace(/_/g, ' ');
}

/** Days with one decimal, as the backend computed them (BR5). */
export function formatDays(days: number): string {
  return days.toFixed(1);
}

export function formatQty(qty: number): string {
  return qty.toLocaleString('en-US');
}

/** Short dollar form: K for thousands, M for millions, B for billions. */
export function formatUsd(value: number): string {
  const scaled = (n: number, suffix: string) => `$${Number(n.toFixed(1)).toLocaleString('en-US')}${suffix}`;
  const abs = Math.abs(value);
  if (abs >= 1e9) return scaled(value / 1e9, 'B');
  if (abs >= 1e6) return scaled(value / 1e6, 'M');
  if (abs >= 1e3) return scaled(value / 1e3, 'K');
  return `$${value.toLocaleString('en-US')}`;
}

const MISSING: Record<string, string> = {
  on_hand: 'on-hand stock',
  build_rate: 'build rate',
  qty_per_vehicle: 'quantity per vehicle',
  daily_usage: 'daily usage',
};

/** ["on_hand"] → "No data: missing on-hand stock" (F4: never an estimate). */
export function missingText(missing: string[] | null | undefined): string {
  const names = (missing ?? []).map((m) => MISSING[m] ?? m.replace(/_/g, ' '));
  return names.length > 0 ? `No data: missing ${names.join(' and ')}` : 'No data';
}
