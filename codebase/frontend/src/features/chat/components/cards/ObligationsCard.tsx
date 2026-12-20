import { motion } from 'motion/react';
import { useId } from 'react';
import { Icon } from '@/components/ui/Icon';
import type { ObligationsResult } from '@/lib/protocol';
import { droppedLine, groupBySupplier } from './obligations';

/**
 * The `obligations` card: per supplier, what the contract terms require, each with its clause number and heading and
 * the clause's own words in a blockquote. Every quote was checked against the stored terms by the tool (C4), hence the
 * "verified" marker; claims that failed the check are only counted. Topics no clause covers are listed apart.
 */
export function ObligationsCard({ data }: { data: ObligationsResult }) {
  const titleId = useId();
  const groups = groupBySupplier(data);
  const dropped = droppedLine(data.dropped_unverified);
  const noClause = data.no_clause ?? [];
  const contract = [data.contract?.title, data.contract?.version ? `version ${data.contract.version}` : null]
    .filter(Boolean)
    .join(' · ');
  const where = [data.site, data.vehicle].filter(Boolean).join(' · ');

  return (
    <motion.section
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, ease: [0.2, 0, 0, 1] }}
      aria-labelledby={titleId}
      data-testid="obligations-card"
      className="mb-3 rounded-card border border-l-4 border-outline-variant border-l-primary bg-surface-container-low px-4 py-3"
    >
      <header>
        <h3 id={titleId} className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
          Supplier obligations
        </h3>
        {contract && (
          <p
            className="mt-0.5 flex items-center gap-1.5 text-sm font-medium text-heading"
            data-testid="contract-title"
          >
            <Icon name="policy" size={16} className="text-muted-icon" />
            <span>{contract}</span>
          </p>
        )}
        {where && <p className="mt-0.5 text-xs text-on-surface-variant">{where}</p>}
      </header>

      {dropped && (
        <p
          className="mt-2 flex items-start gap-1.5 text-sm text-on-surface-variant"
          data-testid="dropped-note"
        >
          <Icon name="info" size={16} className="mt-1 text-primary" />
          {dropped}
        </p>
      )}

      {groups.length === 0 && noClause.length === 0 && (
        <p className="mt-2 text-sm text-on-surface-variant">No obligations were found in the terms.</p>
      )}

      {groups.map((g) => (
        <section
          key={g.key}
          data-testid="supplier-group"
          aria-label={`Obligations of ${g.name}`}
          className="mt-3 border-t border-outline-variant pt-3"
        >
          <h4 className="flex items-center gap-1.5 text-sm font-semibold text-on-surface">
            <Icon name="business" size={16} className="text-muted-icon" />
            {g.name}
          </h4>
          {g.items.length === 0 ? (
            <p className="mt-1 text-sm text-on-surface-variant">No obligations shown for this supplier.</p>
          ) : (
            <ul className="mt-2 space-y-2">
              {g.items.map((item, i) => (
                <li
                  key={`${item.clause_no}-${i}`}
                  data-testid="obligation"
                  className="rounded-control border border-outline-variant bg-surface px-3 py-2"
                >
                  <p className="text-sm text-on-surface">{item.obligation}</p>
                  <p className="mt-1 text-xs font-semibold text-on-surface-variant">
                    Clause {item.clause_no}
                    {item.heading ? ` · ${item.heading}` : ''}
                  </p>
                  <blockquote className="mt-1.5 border-l-2 border-primary pl-2 text-sm italic text-on-surface">
                    “{item.quote}”
                  </blockquote>
                  {item.verified !== false && (
                    <p
                      className="mt-1.5 inline-flex items-center gap-1 text-xs text-on-surface-variant"
                      data-testid="verified"
                    >
                      <Icon name="check_circle" size={14} className="text-primary" />
                      Verified against the terms
                    </p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}

      {noClause.length > 0 && (
        <section
          className="mt-3 rounded-control border border-dashed border-outline bg-surface px-3 py-2"
          data-testid="no-clause"
          aria-label="No clause covers this"
        >
          <h4 className="flex items-center gap-1.5 text-sm font-semibold text-on-surface">
            <Icon name="help" size={16} className="text-muted-icon" />
            No clause covers this
          </h4>
          <ul className="mt-1 space-y-0.5 text-sm text-on-surface-variant">
            {noClause.map((n, i) => (
              <li key={`${n.topic}-${i}`}>
                <span className="font-medium text-on-surface">{n.topic.replace(/_/g, ' ')}</span>
                {n.note ? `: ${n.note}` : ''}
              </li>
            ))}
          </ul>
        </section>
      )}
    </motion.section>
  );
}
