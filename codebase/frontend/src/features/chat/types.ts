/**
 * UI message model for the chat. Wire types (Step, Thought, Source, ...) are re-exported from lib/protocol,
 * which mirrors the SSE protocol in codebase/docs/api-contracts.md.
 */
import type { Card, ProtocolError, Source, Step, Thought, Usage } from '@/lib/protocol';

export type { Card, ChatEvent, ProtocolError, Source, Step, Thought, Usage } from '@/lib/protocol';

export type AssistantStatus = 'streaming' | 'done' | 'error' | 'aborted';

/** Order of first appearance of thoughts and steps, so the thinking timeline can interleave them. */
export interface TimelineEntry {
  kind: 'thought' | 'step';
  id: string;
}

/** A document uploaded with POST /api/documents and sent with a turn as `document_ids`. */
export interface AttachedDocument {
  id: string;
  name: string;
}

export interface UserMessage {
  role: 'user';
  id: string;
  text: string;
  /** Documents sent with this prompt (live turns only; stored sessions don't return them). */
  documents?: AttachedDocument[];
}

export interface AssistantMessage {
  role: 'assistant';
  /** Local id (stable for React keys); the server id lives in `serverId`. */
  id: string;
  /** message_id from the `done` event (or the stored id for loaded history). Needed for feedback. */
  serverId: string | null;
  /** The user prompt this answers (used by retry/regenerate). */
  prompt: string;
  /** Documents sent with the prompt, re-sent by retry/regenerate. */
  documents: AttachedDocument[];
  text: string;
  thoughts: Thought[];
  steps: Step[];
  timeline: TimelineEntry[];
  /** Structured tool results (`card` events), in arrival order; rendered by kind. */
  cards: Card[];
  sources: Source[];
  suggestion: string | null;
  usage: Usage | null;
  latencyMs: number | null;
  model: string | null;
  status: AssistantStatus;
  error: ProtocolError | null;
}

export type Message = UserMessage | AssistantMessage;
