import type { ReactNode } from 'react';
import { formatDuration } from '@/lib/format';
import type { AssistantMessage } from '../types';

/** Per-turn evidence: tokens, latency, model, ids. Handy for demos and debugging. */
export function DiagnosticInfo({
  message,
  sessionId,
}: {
  message: AssistantMessage;
  sessionId: string | null;
}) {
  const rows: Array<[string, ReactNode]> = [
    ['Model', message.model ?? '—'],
    ['Latency', message.latencyMs !== null ? formatDuration(message.latencyMs) : '—'],
    ['Input tokens', message.usage?.input_tokens.toLocaleString() ?? '—'],
    ['Output tokens', message.usage?.output_tokens.toLocaleString() ?? '—'],
    ['Model calls', message.usage?.llm_calls ?? '—'],
    ['Tool / agent steps', message.steps.length],
    ['Sources cited', message.sources.length],
    ['Session id', <code className="break-all font-mono text-xs">{sessionId ?? '—'}</code>],
    ['Message id', <code className="break-all font-mono text-xs">{message.serverId ?? '—'}</code>],
  ];
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-on-surface-variant">{k}</dt>
          <dd className="text-right text-on-surface tabular-nums">{v}</dd>
        </div>
      ))}
    </dl>
  );
}
