import type { RunwayShipment } from '@/lib/protocol';
import { formatQty } from './runway';

/** Shipments as "qty on day N"; excluded ones say why. */
export function RunwayShipments({ items, excluded }: { items: RunwayShipment[]; excluded?: boolean }) {
  if (items.length === 0) return <span className="text-on-surface-variant">None</span>;
  return (
    <ul className="space-y-0.5">
      {items.map((s, i) => (
        <li key={`${s.eta_day}-${i}`} className="whitespace-nowrap">
          <span className="tabular-nums">{formatQty(s.qty)}</span>
          <span className="text-on-surface-variant"> on day {s.eta_day}</span>
          {excluded && <span className="block text-xs text-on-surface-variant">arrives after stock-out</span>}
        </li>
      ))}
    </ul>
  );
}
