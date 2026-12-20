import clsx from 'clsx';
import { AnimatePresence, motion } from 'motion/react';
import { useEffect, useState } from 'react';
import { IconButton } from '@/components/ui/IconButton';
import { Spinner } from '@/components/ui/Spinner';
import { getActivity } from '@/lib/apiClient';
import type { ActivityCall, ActivityPage } from '@/lib/protocol';

const PURPOSES: Record<string, string> = {
  orchestrator: 'Choose tools and write the answer',
  doc_triage: 'Sort the page: typed or handwritten',
  doc_extract: 'Read the page for supplier links',
  clauses: 'Match the contract clauses',
  notice_draft: 'Draft the notice',
  thought_plan: 'Plan the thinking steps',
  suggestion: 'Suggest the next question',
};

export function purposeLabel(purpose: string): string {
  return PURPOSES[purpose] ?? purpose.replace(/_/g, ' ');
}

/** Dollars with enough digits for sub-cent calls. */
export function formatCost(usd: number): string {
  if (usd === 0) return '$0';
  return usd < 0.1 ? `$${usd.toFixed(4)}` : `$${usd.toFixed(3)}`;
}

export function formatTime(ms: number): string {
  return `${(ms / 1000).toFixed(1)} s`;
}

function CallRow({ call }: { call: ActivityCall }) {
  return (
    <li className="rounded-card border border-outline-variant bg-surface p-3" data-testid="activity-call">
      <div className="flex items-start justify-between gap-2">
        <div className="text-sm font-medium text-on-surface">{purposeLabel(call.purpose)}</div>
        <div className="shrink-0 text-xs text-on-surface-variant">
          {formatTime(call.latency_ms)} · {formatCost(call.cost_usd)}
        </div>
      </div>
      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs">
        <span className="rounded-[4px] border border-outline-variant px-1.5 py-0.5 font-medium text-primary">
          {call.model}
        </span>
        <span className="rounded-[4px] bg-surface-container px-1.5 py-0.5 text-on-surface-variant">
          {call.route}
        </span>
        {call.escalated && (
          <span className="rounded-[4px] bg-primary-container px-1.5 py-0.5 text-on-surface">escalated</span>
        )}
      </div>
      <p className="mt-1 text-sm text-on-surface-variant">{call.reason}</p>
    </li>
  );
}

function Totals({ page }: { page: ActivityPage }) {
  const t = page.totals;
  return (
    <section
      aria-label="Totals"
      className="mx-3 mb-3 rounded-card border border-outline-variant bg-surface p-3"
    >
      <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
        <dt className="text-on-surface-variant">Calls</dt>
        <dd className="text-right font-medium">{t.calls}</dd>
        <dt className="text-on-surface-variant">Time (added up)</dt>
        <dd className="text-right font-medium">{formatTime(t.latency_ms)}</dd>
        <dt className="text-on-surface-variant">Cost with routing</dt>
        <dd className="text-right font-medium">{formatCost(t.cost_usd)}</dd>
        <dt className="text-on-surface-variant">Cost, every call on the strong model</dt>
        <dd className="text-right font-medium">{formatCost(t.baseline_cost_usd)}</dd>
        <dt className="font-medium text-on-surface">Saving</dt>
        <dd className={clsx('text-right font-semibold', t.saving_pct !== null && 'text-primary')}>
          {t.saving_pct === null ? '—' : `${t.saving_pct}% (${formatCost(t.saving_usd)})`}
        </dd>
      </dl>
      <p className="mt-2 text-xs text-on-surface-variant">
        Estimates from list prices for the same tokens, not a bill.
      </p>
    </section>
  );
}

interface Props {
  open: boolean;
  sessionId: string | null;
  /** Changes when a turn starts or finishes, so the panel reloads. */
  refreshKey: unknown;
  onClose: () => void;
}

/** Right-hand sheet: the session's model calls, with the totals against sending every call to the strong model. */
export function ActivityPanel({ open, sessionId, refreshKey, onClose }: Props) {
  const [page, setPage] = useState<ActivityPage | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open || !sessionId) return;
    let cancelled = false;
    getActivity(sessionId)
      .then((p) => {
        if (cancelled) return;
        setPage(p);
        setError(null);
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(e instanceof Error ? e.message : 'Could not load AI activity');
      });
    return () => {
      cancelled = true;
    };
  }, [open, sessionId, refreshKey]);

  return (
    <AnimatePresence>
      {open && (
        <motion.aside
          key="activity"
          aria-label="AI Activity"
          initial={{ x: '100%' }}
          animate={{ x: 0 }}
          exit={{ x: '100%' }}
          transition={{ duration: 0.32, ease: [0.2, 0, 0, 1] }}
          className="fixed inset-y-0 right-0 z-40 flex w-full flex-col border-l border-outline-variant bg-surface-container-low shadow-menu sm:w-[420px]"
        >
          <div className="flex h-16 shrink-0 items-center justify-between pl-5 pr-2">
            <h2 className="text-lg font-semibold text-heading">AI Activity</h2>
            <IconButton icon="close" label="Close AI Activity" onClick={onClose} />
          </div>
          {!sessionId ? (
            <p className="px-5 text-sm text-on-surface-variant">
              Ask a question first. Its model calls show here.
            </p>
          ) : error ? (
            <p role="alert" className="px-5 text-sm text-on-surface-variant">
              {error}
            </p>
          ) : !page ? (
            <div className="flex justify-center py-8">
              <Spinner size={24} label="Loading AI activity" />
            </div>
          ) : page.totals.calls === 0 ? (
            <p className="px-5 text-sm text-on-surface-variant">No model calls recorded for this chat yet.</p>
          ) : (
            <>
              <Totals page={page} />
              <ol className="flex-1 space-y-2 overflow-y-auto px-3 pb-6" aria-label="Model calls">
                {page.items.map((c) => (
                  <CallRow key={c.id} call={c} />
                ))}
              </ol>
            </>
          )}
        </motion.aside>
      )}
    </AnimatePresence>
  );
}
