import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ThinkingPanel } from '@/features/chat/components/ThinkingPanel';
import { createAssistantMessage } from '@/features/chat/reducer';
import type { AssistantMessage, Step } from '@/features/chat/types';

const step = (id: string, started: number, ended: number): Step => ({
  id,
  kind: 'tool',
  name: 'graph_trace_exposure',
  label: 'Traced exposure',
  status: 'done',
  started_at: started,
  ended_at: ended,
});

function finished(latencyMs: number | null): AssistantMessage {
  const steps = [step('s1', 1000, 1020), step('s2', 1100, 1136)];
  return {
    ...createAssistantMessage('a-1', 'q'),
    text: 'Answer',
    status: 'done',
    steps,
    timeline: steps.map((s) => ({ kind: 'step' as const, id: s.id })),
    latencyMs,
  };
}

describe('ThinkingPanel label', () => {
  it("shows the turn's real elapsed time from done.latency_ms, not the tool steps' time", () => {
    render(<ThinkingPanel message={finished(4800)} />);
    expect(screen.getByRole('button').textContent).toContain('2 steps · 4.8 s');
  });

  it('falls back to the longest step for a reloaded session without latency', () => {
    render(<ThinkingPanel message={finished(null)} />);
    expect(screen.getByRole('button').textContent).toContain('2 steps · 36 ms');
  });
});
