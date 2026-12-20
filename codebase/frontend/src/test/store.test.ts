import { beforeEach, describe, expect, it } from 'vitest';
import { createAssistantMessage, reduceAssistant } from '@/features/chat/reducer';
import { useChatStore } from '@/features/chat/store';
import type { ChatEvent, Step } from '@/features/chat/types';

const runningStep: Step = {
  id: 'call-1',
  kind: 'tool',
  name: 'search_knowledge',
  label: 'Searching the knowledge base',
  status: 'running',
  args: { query: 'Agentic UX scoring' },
  summary: null,
  started_at: 1000,
  ended_at: null,
};

const sequence: ChatEvent[] = [
  { type: 'session', data: { session_id: 's-1', title: 'How is Agentic UX scored?' } },
  { type: 'thought', data: { id: 't1', stage: 'understand', text: 'Understanding the question…' } },
  { type: 'step', data: runningStep },
  { type: 'thought', data: { id: 't2', stage: 'search', text: 'Looking for the judging rubric…' } },
  {
    type: 'step',
    data: {
      ...runningStep,
      status: 'done',
      args: null,
      summary: '5 results',
      ended_at: 1850,
      label: 'Searched knowledge base',
    },
  },
  { type: 'text', data: { delta: 'Agentic UX is ' } },
  { type: 'thought', data: { id: 't3', stage: 'compose', text: 'Too late, ignored' } },
  { type: 'text', data: { delta: 'scored 1–5 [1].' } },
  {
    type: 'sources',
    data: {
      items: [{ n: 1, title: 'How judging works', url: 'https://x/judging', snippet: '…', slug: 'judging' }],
    },
  },
  { type: 'suggestion', data: { next_prompt: 'What trust features do judges look for?' } },
  {
    type: 'done',
    data: {
      message_id: 'm-1',
      usage: { input_tokens: 10, output_tokens: 20, llm_calls: 3 },
      latency_ms: 2400,
      model: 'm',
    },
  },
];

describe('reduceAssistant', () => {
  it('reduces a full event sequence into the final message', () => {
    const msg = sequence.reduce(reduceAssistant, createAssistantMessage('a-1', 'How is Agentic UX scored?'));
    expect(msg.status).toBe('done');
    expect(msg.text).toBe('Agentic UX is scored 1–5 [1].');
    expect(msg.serverId).toBe('m-1');
    expect(msg.sources).toHaveLength(1);
    expect(msg.suggestion).toBe('What trust features do judges look for?');
    expect(msg.usage?.llm_calls).toBe(3);
    expect(msg.latencyMs).toBe(2400);
    expect(msg.timeline).toEqual([
      { kind: 'thought', id: 't1' },
      { kind: 'step', id: 'call-1' },
      { kind: 'thought', id: 't2' },
    ]);
  });

  it('upserts steps by id and keeps args from the running frame', () => {
    const msg = sequence.slice(0, 5).reduce(reduceAssistant, createAssistantMessage('a-1', 'q'));
    expect(msg.steps).toHaveLength(1);
    expect(msg.steps[0]).toMatchObject({
      status: 'done',
      summary: '5 results',
      ended_at: 1850,
      label: 'Searched knowledge base',
      args: { query: 'Agentic UX scoring' },
    });
  });

  it('ignores thoughts after the first text delta', () => {
    const msg = sequence.reduce(reduceAssistant, createAssistantMessage('a-1', 'q'));
    expect(msg.thoughts.map((t) => t.id)).toEqual(['t1', 't2']);
  });

  it('marks the message as errored and fails running steps on an error event', () => {
    const msg = [
      sequence[2],
      { type: 'error', data: { code: 'model', message: 'Overloaded', retryable: true } } as ChatEvent,
    ].reduce(reduceAssistant, createAssistantMessage('a-1', 'q'));
    expect(msg.status).toBe('error');
    expect(msg.error?.retryable).toBe(true);
    expect(msg.steps[0].status).toBe('error');
  });
});

describe('useChatStore', () => {
  beforeEach(() => useChatStore.getState().newChat());

  it('drives a turn: session id, suggestion placeholder and streaming flag', () => {
    const store = useChatStore.getState();
    const id = store.beginTurn('How is Agentic UX scored?');
    expect(useChatStore.getState().streaming).toBe(true);
    for (const ev of sequence) useChatStore.getState().applyEvent(id, ev);
    const s = useChatStore.getState();
    expect(s.sessionId).toBe('s-1');
    expect(s.suggestion).toBe('What trust features do judges look for?');
    expect(s.streaming).toBe(false);
    expect(s.messages.map((m) => m.role)).toEqual(['user', 'assistant']);
  });

  it('marks an aborted turn and lets retry drop it', () => {
    const id = useChatStore.getState().beginTurn('q');
    useChatStore.getState().applyEvent(id, sequence[2]);
    useChatStore.getState().endTurn(id, { status: 'aborted' });
    const msg = useChatStore.getState().messages[1];
    expect(msg.role === 'assistant' && msg.status).toBe('aborted');
    useChatStore.getState().dropTurn(id);
    expect(useChatStore.getState().messages).toHaveLength(0);
  });
});
