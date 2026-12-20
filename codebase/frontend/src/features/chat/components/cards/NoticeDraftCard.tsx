import clsx from 'clsx';
import { motion } from 'motion/react';
import { useId, useState } from 'react';
import { Icon } from '@/components/ui/Icon';
import { approveNotice } from '@/lib/apiClient';
import { HttpError } from '@/lib/http';
import type { Notice } from '@/lib/protocol';

type Phase = 'draft' | 'approving' | 'approved';

/**
 * The `notice_draft` card: a supplier notice drafted from the terms. It is always labelled as a draft needing a
 * person's approval; Approve records that approval (POST /api/notices/{id}/approve) and nothing else. Nothing in the
 * product sends a notice, so there is no send control here (C1).
 */
export function NoticeDraftCard({ data }: { data: Notice }) {
  const titleId = useId();
  const [phase, setPhase] = useState<Phase>(data.status === 'approved' ? 'approved' : 'draft');
  const [error, setError] = useState<string | null>(null);
  const approved = phase === 'approved';
  const where = [data.supplier?.name, data.site].filter(Boolean).join(' · ');

  async function approve() {
    if (phase !== 'draft') return;
    setPhase('approving');
    setError(null);
    try {
      await approveNotice(data.id);
      setPhase('approved');
    } catch (e) {
      if (e instanceof HttpError && e.status === 409 && e.code === 'already_approved') {
        setPhase('approved');
        return;
      }
      setPhase('draft');
      setError("Couldn't record the approval. Check your connection and try again.");
    }
  }

  return (
    <motion.section
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, ease: [0.2, 0, 0, 1] }}
      aria-labelledby={titleId}
      data-testid="notice-draft-card"
      className="mb-3 rounded-card border border-l-4 border-outline-variant border-l-primary bg-surface-container-low px-4 py-3"
    >
      <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <h3 id={titleId} className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
            Supplier notice
          </h3>
          {where && (
            <p className="mt-0.5 flex items-center gap-1.5 text-sm font-medium text-heading">
              <Icon name="business" size={16} className="text-muted-icon" />
              <span>{where}</span>
            </p>
          )}
        </div>
        <span
          data-testid="notice-status"
          data-status={approved ? 'approved' : 'draft'}
          className={clsx(
            'inline-flex shrink-0 items-center gap-1 rounded-chip border px-2 py-0.5 text-sm font-semibold',
            approved
              ? 'border-outline bg-surface text-on-surface'
              : 'border-primary bg-primary-container text-on-primary-container',
          )}
        >
          <Icon name={approved ? 'check_circle' : 'edit_note'} size={16} />
          {approved ? 'Approved: not sent' : 'Draft: needs approval'}
        </span>
      </header>

      <p
        className="mt-3 whitespace-pre-wrap rounded-control border border-outline-variant bg-surface px-3 py-2 text-sm text-on-surface"
        data-testid="notice-body"
      >
        {data.body}
      </p>

      {(data.clauses?.length ?? 0) > 0 && (
        <div className="mt-2" data-testid="notice-clauses">
          <p className="text-xs font-semibold text-on-surface-variant">Cites</p>
          <ul className="mt-0.5 space-y-0.5 text-sm text-on-surface">
            {data.clauses!.map((c) => (
              <li key={c.clause_no}>
                Clause {c.clause_no}
                {c.heading ? ` · ${c.heading}` : ''}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2">
        {!approved && (
          <button
            type="button"
            onClick={() => void approve()}
            disabled={phase === 'approving'}
            className="inline-flex items-center gap-1.5 rounded-control bg-primary px-3 py-1.5 text-sm font-semibold text-on-primary hover:opacity-90 disabled:opacity-60"
          >
            <Icon name="check" size={16} />
            {phase === 'approving' ? 'Approving…' : 'Approve'}
          </button>
        )}
        <p className="text-xs text-on-surface-variant" data-testid="notice-note">
          Line Down only drafts notices; nothing is sent.
        </p>
      </div>

      {error && (
        <p role="alert" className="mt-2 text-sm text-on-error-container" data-testid="notice-error">
          {error}
        </p>
      )}
    </motion.section>
  );
}
