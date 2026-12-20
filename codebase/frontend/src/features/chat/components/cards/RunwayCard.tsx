import clsx from 'clsx';
import { motion } from 'motion/react';
import { useId } from 'react';
import { Icon } from '@/components/ui/Icon';
import type { RunwayResult } from '@/lib/protocol';
import { formatDays, formatQty, formatUsd, missingText, unitLabel } from './runway';
import { RunwayShipments } from './RunwayShipments';

/**
 * The `runway` card: line runway in production days with the limiting part, a per-part inputs table, the weekly
 * revenue at risk (counted once per vehicle) and what the figure excludes. All numbers are the tool result
 * verbatim (BR5, BR6); a part with a missing input shows which input, never an estimate (F4).
 */
export function RunwayCard({ data }: { data: RunwayResult }) {
  const titleId = useId();
  const unit = unitLabel(data.unit);
  const { line } = data;
  const limiting = line?.limiting_part ?? null;
  const excludes = data.excludes || 'supplier-held stock';

  return (
    <motion.section
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, ease: [0.2, 0, 0, 1] }}
      aria-labelledby={titleId}
      data-testid="runway-card"
      className="mb-3 rounded-card border border-l-4 border-outline-variant border-l-primary bg-surface-container-low px-4 py-3"
    >
      <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <h3 id={titleId} className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
            Production runway
          </h3>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-sm font-medium text-heading">
            <Icon name="local_shipping" size={16} className="text-muted-icon" />
            <span>{data.vehicle}</span>
            {line && (
              <>
                <span className="text-on-surface-variant" aria-hidden="true">
                  ·
                </span>
                <span>{line.name} line</span>
              </>
            )}
          </p>
        </div>
        {line && (
          <div className="text-right" data-testid="line-runway">
            {line.days !== null ? (
              <p className="text-heading">
                <span className="text-2xl font-semibold tabular-nums">{formatDays(line.days)}</span>{' '}
                <span className="text-sm font-medium">{unit}</span>
              </p>
            ) : (
              <p className="text-sm font-medium text-on-surface">Line runway: no data</p>
            )}
            {limiting && (
              <p className="text-xs text-on-surface-variant">
                Limited by <span className="font-semibold text-on-surface">{limiting}</span>
              </p>
            )}
          </div>
        )}
      </header>

      {line && data.note && (
        <p className="mt-2 flex items-start gap-2 text-sm text-on-surface-variant" data-testid="line-note">
          <Icon name="info" size={16} className="mt-1 text-primary" />
          {data.note}
        </p>
      )}

      {!line ? (
        <p className="mt-2 flex items-start gap-2 text-sm text-on-surface-variant" data-testid="runway-note">
          <Icon name="info" size={16} className="mt-1 text-primary" />
          No confirmed exposure, so no runway to compute.
        </p>
      ) : (
        <>
          {data.parts.length > 0 && (
            <div
              className="mt-3 overflow-x-auto rounded-control border border-outline-variant bg-surface"
              tabIndex={0}
              role="region"
              aria-label="Runway inputs by part"
            >
              <table className="w-full border-collapse text-left text-sm">
                <caption className="sr-only">
                  Runway inputs by part for {data.vehicle}, in {unit}
                </caption>
                <thead className="bg-surface-container text-xs text-on-surface-variant">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-semibold">
                      Part
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-semibold">
                      On hand
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-semibold">
                      Daily usage
                    </th>
                    <th scope="col" className="px-3 py-2 font-semibold">
                      Shipments counted
                    </th>
                    <th scope="col" className="px-3 py-2 font-semibold">
                      Shipments excluded
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-semibold">
                      Runway ({unit})
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.parts.map((p, i) => {
                    const isLimiting = limiting !== null && p.part === limiting;
                    return (
                      <tr
                        key={p.part_ref ?? `${p.part}-${i}`}
                        data-limiting={isLimiting || undefined}
                        className={clsx(
                          'border-t border-outline-variant align-top',
                          isLimiting && 'bg-primary-container text-on-primary-container',
                        )}
                      >
                        <th scope="row" className="px-3 py-2 font-medium">
                          {p.part}
                          {isLimiting && (
                            <span className="ml-1.5 inline-block rounded-chip border border-primary px-1.5 text-xs font-semibold">
                              Limiting
                            </span>
                          )}
                        </th>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {p.on_hand !== null ? formatQty(p.on_hand) : '—'}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {p.daily_usage !== null ? `${formatQty(p.daily_usage)}/day` : '—'}
                        </td>
                        <td className="px-3 py-2">
                          <RunwayShipments items={p.in_transit_counted ?? []} />
                        </td>
                        <td className="px-3 py-2">
                          <RunwayShipments items={p.in_transit_excluded ?? []} excluded />
                        </td>
                        <td className="px-3 py-2 text-right" data-testid="part-days">
                          {p.days !== null ? (
                            <span className="font-semibold tabular-nums">{formatDays(p.days)}</span>
                          ) : (
                            <span className="text-on-error-container">{missingText(p.missing)}</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {data.revenue_weekly_usd !== null && data.revenue_weekly_usd !== undefined && (
            <p className="mt-3 text-sm text-on-surface" data-testid="revenue">
              <span className="text-on-surface-variant">Revenue at risk: </span>
              <span className="font-semibold">{formatUsd(data.revenue_weekly_usd)} per week</span>
              {data.revenue_counted_once && (
                <span className="text-on-surface-variant"> (counted once for the vehicle)</span>
              )}
            </p>
          )}
        </>
      )}

      <p className="mt-2 text-xs text-on-surface-variant" data-testid="runway-excludes">
        Excludes {excludes}
      </p>
    </motion.section>
  );
}
