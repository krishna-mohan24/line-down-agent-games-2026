import type { AssistantMessage, AttachedDocument, Card, ChatEvent, Step } from './types';

export function createAssistantMessage(
  id: string,
  prompt: string,
  documents: AttachedDocument[] = [],
): AssistantMessage {
  return {
    role: 'assistant',
    id,
    serverId: null,
    prompt,
    documents,
    text: '',
    thoughts: [],
    steps: [],
    timeline: [],
    cards: [],
    sources: [],
    suggestion: null,
    usage: null,
    latencyMs: null,
    model: null,
    status: 'streaming',
    error: null,
  };
}

function upsertStep(steps: Step[], step: Step): Step[] {
  const i = steps.findIndex((s) => s.id === step.id);
  if (i === -1) return [...steps, step];
  const next = steps.slice();
  // Merge so a "done" frame without args keeps the args from the "running" frame.
  next[i] = { ...steps[i], ...step, args: step.args ?? steps[i].args };
  return next;
}

/** Replace a card with the same id and kind (a resent frame), otherwise append. */
function upsertCard(cards: Card[], card: Card): Card[] {
  const i = cards.findIndex((c) => c.id === card.id && c.kind === card.kind);
  if (i === -1) return [...cards, card];
  const next = cards.slice();
  next[i] = card;
  return next;
}

/**
 * Pure reducer: one protocol event → the next assistant message. `session` is handled by the store
 * (it belongs to the conversation, not the message).
 */
export function reduceAssistant(msg: AssistantMessage, ev: ChatEvent): AssistantMessage {
  switch (ev.type) {
    case 'thought': {
      // Thoughts are a pre-answer narration: ignore any that arrive after the first answer text.
      if (msg.text.length > 0 || msg.thoughts.some((t) => t.id === ev.data.id)) return msg;
      return {
        ...msg,
        thoughts: [...msg.thoughts, ev.data],
        timeline: [...msg.timeline, { kind: 'thought', id: ev.data.id }],
      };
    }
    case 'step': {
      const known = msg.steps.some((s) => s.id === ev.data.id);
      return {
        ...msg,
        steps: upsertStep(msg.steps, ev.data),
        timeline: known ? msg.timeline : [...msg.timeline, { kind: 'step', id: ev.data.id }],
      };
    }
    case 'text':
      return { ...msg, text: msg.text + ev.data.delta };
    case 'card':
      if (!ev.data || typeof ev.data.kind !== 'string') return msg;
      return { ...msg, cards: upsertCard(msg.cards, ev.data) };
    case 'sources':
      return { ...msg, sources: ev.data.items };
    case 'suggestion':
      return { ...msg, suggestion: ev.data.next_prompt || null };
    case 'done':
      return {
        ...msg,
        status: 'done',
        serverId: ev.data.message_id,
        usage: ev.data.usage,
        latencyMs: ev.data.latency_ms,
        model: ev.data.model,
        // A step still "running" when the turn is done will never finish.
        steps: msg.steps.map((s): Step => (s.status === 'running' ? { ...s, status: 'done' } : s)),
      };
    case 'error':
      return {
        ...msg,
        status: 'error',
        error: ev.data,
        steps: msg.steps.map((s): Step => (s.status === 'running' ? { ...s, status: 'error' } : s)),
      };
    case 'session':
      return msg;
  }
}
