import clsx from 'clsx';
import { motion } from 'motion/react';
import { useId } from 'react';
import { Icon } from '@/components/ui/Icon';
import type { ExposureResult, ExposureVerdict } from '@/lib/protocol';
import { VERDICTS } from './exposure';
import { ExposurePathChain } from './ExposurePathChain';
import { UnknownsSection } from './UnknownsSection';
import { VerdictBadge } from './VerdictBadge';

const ACCENT: Record<ExposureVerdict, string> = {
  exposed: 'border-l-error',
  cannot_rule_out: 'border-l-error',
  not_exposed: 'border-l-primary',
};

/**
 * The `exposure` card: the backend's rule-decided verdict (shown verbatim, never derived from the answer text,
 * product F6), the site and vehicle, every confirmed path with the evidence for each link, and the suppliers
 * with no upstream records.
 */
export function ExposureCard({ data }: { data: ExposureResult }) {
  const titleId = useId();
  const { verdict } = data;
  const paths = data.paths ?? [];
  const checked = data.checked_vehicles ?? [];
  const siteName = data.site?.name || data.site?.query || 'Unknown site';
  const siteMatch = data.site?.match ?? (data.site && !data.site.id && !data.site.name ? 'none' : 'exact');
  const candidates = data.site?.candidates ?? [];
  const matchIcon = siteMatch === 'none' ? 'warning' : 'search';
  const vehicleName = data.vehicle?.name ?? (checked.length > 0 ? 'All vehicles' : null);

  return (
    <motion.section
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, ease: [0.2, 0, 0, 1] }}
      aria-labelledby={titleId}
      data-testid="exposure-card"
      className={clsx(
        'mb-3 rounded-card border border-l-4 border-outline-variant bg-surface-container-low px-4 py-3',
        ACCENT[verdict],
      )}
    >
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 id={titleId} className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
            Exposure check
          </h3>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-sm font-medium text-heading">
            <Icon name="factory" size={16} className="text-muted-icon" />
            <span>{siteName}</span>
            {vehicleName && (
              <>
                <span aria-hidden="true">→</span>
                <span className="sr-only">to</span>
                <Icon name="local_shipping" size={16} className="text-muted-icon" />
                <span>{vehicleName}</span>
              </>
            )}
          </p>
        </div>
        <VerdictBadge verdict={verdict} />
      </header>

      <p className="mt-2 text-sm text-on-surface-variant">{VERDICTS[verdict].meaning}</p>
      {siteMatch !== 'exact' && (
        <div className="mt-1.5 text-xs text-on-surface-variant" data-testid="site-match">
          <span
            className={clsx(
              'mr-1.5 inline-flex items-center gap-1 rounded-control border px-1.5 py-0.5 font-medium',
              siteMatch === 'none' ? 'border-error text-error' : 'border-outline-variant text-on-surface',
            )}
          >
            <Icon name={matchIcon} size={14} />
            {siteMatch === 'none' ? 'Site not in map' : `Matched to ${data.site?.name}`}
          </span>
          {siteMatch === 'none' ? (
            <>
              “{data.site?.query}” isn’t in the supplier map, so it has no confirmed links. Check the name.
              {candidates.length > 0 && <> Nearest: {candidates.join(', ')}.</>}
            </>
          ) : (
            <>
              I matched “{data.site?.query}” to “{data.site?.name}”.
              {candidates.length > 0 && <> Other close names: {candidates.join(', ')}.</>}
            </>
          )}
        </div>
      )}

      {paths.length > 0 && (
        <div className="mt-3">
          <h4 className="text-sm font-semibold text-on-surface">
            Confirmed {paths.length === 1 ? 'path' : `paths (${paths.length})`}
          </h4>
          <ul className="mt-1.5 space-y-2">
            {paths.map((p, i) => (
              <ExposurePathChain key={i} path={p} index={i} />
            ))}
          </ul>
        </div>
      )}

      <UnknownsSection data={data} />

      {!data.vehicle && checked.length > 0 && (
        <div className="mt-3">
          <h4 className="text-sm font-semibold text-on-surface">Vehicles checked ({checked.length})</h4>
          <ul className="mt-1.5 flex flex-wrap gap-2">
            {checked.map((v, i) => (
              <li
                key={v.id ?? `${v.name}-${i}`}
                className="flex items-center gap-2 rounded-control border border-outline-variant bg-surface px-2 py-1 text-sm"
              >
                <span className="text-on-surface">{v.name}</span>
                <VerdictBadge verdict={v.verdict} size="sm" />
              </li>
            ))}
          </ul>
        </div>
      )}
    </motion.section>
  );
}
