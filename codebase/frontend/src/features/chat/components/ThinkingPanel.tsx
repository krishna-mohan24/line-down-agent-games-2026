import clsx from 'clsx';
import { AnimatePresence, motion } from 'motion/react';
import { useState } from 'react';
import { Icon } from '@/components/ui/Icon';
import { formatDuration } from '@/lib/format';
import type { AssistantMessage } from '../types';
import { StepCard } from './StepCard';
import { ThoughtLine } from './ThoughtLine';

function latestStatus(m: AssistantMessage): string {
  const running = [...m.steps].reverse().find((s) => s.status === 'running');
  const last = m.timeline[m.timeline.length - 1];
  if (last?.kind === 'thought') return m.thoughts.find((t) => t.id === last.id)?.text ?? 'Thinking…';
  if (running) return `${running.label}…`;
  return 'Thinking…';
}

/**
 * "Show thinking": the narrated plan (thoughts) interleaved with real tool steps. Open while the agent
 * works, collapses on its own once answer text starts, and can be reopened.
 */
export function ThinkingPanel({ message }: { message: AssistantMessage }) {
  const thinking = message.status === 'streaming' && message.text.length === 0;
  const [override, setOverride] = useState<boolean | null>(null);
  const open = override ?? thinking;

  if (message.timeline.length === 0 && !thinking) return null;

  const stepCount = message.steps.length;
  // The whole turn's time (`done.latency_ms`), not just the tool steps, which can be a small part of it.
  // Reloaded sessions have no latency: fall back to the longest step.
  const elapsed =
    message.latencyMs ??
    (message.steps.length > 0
      ? Math.max(...message.steps.map((s) => (s.ended_at ?? s.started_at) - s.started_at))
      : null);

  return (
    <div className="mb-3">
      <button
        type="button"
        onClick={() => setOverride(!open)}
        aria-expanded={open}
        className="-ml-2 inline-flex max-w-full items-center gap-1.5 rounded-control py-1.5 pl-2 pr-3 text-sm transition-colors hover:bg-on-surface/6"
      >
        {thinking ? (
          <span className="shimmer-text truncate font-medium" aria-live="polite">
            {latestStatus(message)}
          </span>
        ) : (
          <span className="truncate font-medium text-on-surface-variant">
            {open ? 'Hide thinking' : 'Show thinking'}
            {stepCount > 0 && (
              <span className="font-normal">
                {' '}
                · {stepCount} {stepCount === 1 ? 'step' : 'steps'}
                {elapsed ? ` · ${formatDuration(elapsed)}` : ''}
              </span>
            )}
          </span>
        )}
        <Icon
          name="expand_more"
          size={20}
          className={clsx(
            'shrink-0 text-on-surface-variant transition-transform duration-200',
            open && 'rotate-180',
          )}
        />
      </button>

      <AnimatePresence initial={false}>
        {open && message.timeline.length > 0 && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.3, ease: [0.2, 0, 0, 1] }}
            className="overflow-hidden"
          >
            <ol className="relative mt-1 pl-0.5" aria-label="Thinking steps">
              <span
                className="absolute bottom-3 left-[11px] top-3 w-px bg-outline-variant"
                aria-hidden="true"
              />
              {message.timeline.map((entry) => {
                if (entry.kind === 'thought') {
                  const t = message.thoughts.find((x) => x.id === entry.id);
                  return t ? <ThoughtLine key={`t-${t.id}`} thought={t} /> : null;
                }
                const s = message.steps.find((x) => x.id === entry.id);
                return s ? <StepCard key={`s-${s.id}`} step={s} /> : null;
              })}
            </ol>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
