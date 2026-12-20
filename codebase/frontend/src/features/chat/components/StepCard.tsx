import clsx from 'clsx';
import { motion } from 'motion/react';
import { useState } from 'react';
import { Icon } from '@/components/ui/Icon';
import { Spinner } from '@/components/ui/Spinner';
import { formatArg, formatDuration, truncate } from '@/lib/format';
import type { Step } from '../types';

function stepIcon(step: Step): string {
  if (step.kind === 'agent') return 'smart_toy';
  const n = step.name.toLowerCase();
  if (n.includes('search')) return 'travel_explore';
  if (n.includes('article') || n.includes('read') || n.includes('get')) return 'article';
  return 'build';
}

/** A real tool/agent step: icon, label, args chips, spinner → check/error, duration, expandable details. */
export function StepCard({ step }: { step: Step }) {
  const [open, setOpen] = useState(false);
  const args = Object.entries(step.args ?? {});
  const duration = step.ended_at ? formatDuration(step.ended_at - step.started_at) : '';
  const hasDetails = args.length > 0 || Boolean(step.summary);

  return (
    <motion.li
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: [0.2, 0, 0, 1] }}
      className="relative flex gap-3 py-1.5"
    >
      <span
        className="relative z-10 mt-2 flex h-6 w-6 shrink-0 items-center justify-center rounded-chip border border-outline-variant bg-surface ring-4 ring-background"
        aria-hidden="true"
      >
        <Icon name={stepIcon(step)} size={14} className="text-primary" />
      </span>
      <div className="min-w-0 flex-1 rounded-card border border-outline-variant bg-surface px-3 py-2">
        <button
          type="button"
          onClick={() => hasDetails && setOpen((o) => !o)}
          aria-expanded={hasDetails ? open : undefined}
          aria-label={`${step.label}, ${step.status}`}
          className={clsx('flex w-full items-center gap-2 text-left', !hasDetails && 'cursor-default')}
        >
          <span className="min-w-0 flex-1 truncate text-sm font-medium text-on-surface">{step.label}</span>
          {step.summary && step.status !== 'running' && (
            <span className="hidden shrink-0 text-xs text-on-surface-variant sm:inline">
              {truncate(step.summary, 40)}
            </span>
          )}
          {duration && (
            <span className="shrink-0 text-xs tabular-nums text-on-surface-variant">{duration}</span>
          )}
          {step.status === 'running' && <Spinner size={16} label="Running" />}
          {step.status === 'done' && <Icon name="check_circle" size={18} filled className="text-success" />}
          {step.status === 'error' && <Icon name="error" size={18} filled className="text-error" />}
          {hasDetails && (
            <Icon
              name="expand_more"
              size={18}
              className={clsx(
                'text-on-surface-variant transition-transform duration-200',
                open && 'rotate-180',
              )}
            />
          )}
        </button>
        {args.length > 0 && (
          <div className="mt-1.5 flex flex-wrap gap-1">
            {args.map(([k, v]) => (
              <span
                key={k}
                className="inline-flex max-w-full items-center gap-1 rounded-[4px] border border-outline-variant bg-surface-container-low px-2 py-0.5 text-xs text-on-surface-variant"
              >
                <span className="font-medium">{k}</span>
                <span className="truncate font-mono">{truncate(formatArg(v), 48)}</span>
              </span>
            ))}
          </div>
        )}
        {open && (
          <div className="mt-2 space-y-2 border-t border-outline-variant pt-2 text-xs text-on-surface-variant">
            {step.summary && (
              <p>
                <span className="font-medium text-on-surface">Result: </span>
                {step.summary}
              </p>
            )}
            {args.length > 0 && (
              <pre className="overflow-x-auto rounded-lg bg-surface-container p-2 font-mono text-[11px] leading-4">
                {JSON.stringify(step.args, null, 2)}
              </pre>
            )}
            <p>
              {step.kind === 'agent' ? 'Agent' : 'Tool'} <code className="font-mono">{step.name}</code>
            </p>
          </div>
        )}
      </div>
    </motion.li>
  );
}
