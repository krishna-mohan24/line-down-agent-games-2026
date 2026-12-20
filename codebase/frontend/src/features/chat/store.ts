import { create } from 'zustand';
import { config } from '@/lib/config';
import { localId } from '@/lib/format';
import type { SessionDetail } from '@/lib/protocol';
import { createAssistantMessage, reduceAssistant } from './reducer';
import type { AssistantMessage, AttachedDocument, ChatEvent, Message, ProtocolError } from './types';

const AGENT_KEY = 'ma-agent';

function initialAgent(): string {
  try {
    return localStorage.getItem(AGENT_KEY) || config.defaultAgent;
  } catch {
    return config.defaultAgent;
  }
}

export interface SourcesPanelState {
  messageId: string;
  /** Citation number highlighted in the panel (from a chip click). */
  focus: number | null;
}

/** A document attached in the composer: uploading, or uploaded and ready to send with the next turn. */
export interface ComposerAttachment {
  /** Local key (not the document id: that exists only after the upload). */
  key: string;
  name: string;
  status: 'uploading' | 'ready';
  /** Set once the upload succeeds. */
  documentId: string | null;
}

export interface ChatState {
  agentId: string;
  sessionId: string | null;
  messages: Message[];
  streaming: boolean;
  /** Agent-suggested next prompt: the composer placeholder and the follow-up chip. */
  suggestion: string | null;
  draft: string;
  /** Up to MAX_ATTACHMENTS documents for the next turn, in the order they were attached (BL-011). */
  attachments: ComposerAttachment[];
  /** Why the last attach failed (client-side check or the server's message, verbatim). */
  attachmentError: string | null;
  sourcesPanel: SourcesPanelState | null;
  /** Citation number hovered in the Sources panel; matching inline chips highlight. */
  hoveredSource: { messageId: string; n: number } | null;

  setAgent: (agentId: string) => void;
  setDraft: (draft: string) => void;
  addAttachment: (attachment: ComposerAttachment) => void;
  updateAttachment: (key: string, patch: Partial<ComposerAttachment>) => void;
  removeAttachmentByKey: (key: string) => void;
  clearAttachments: () => void;
  setAttachmentError: (error: string | null) => void;
  newChat: () => void;
  /** Adds the user message and an empty streaming assistant message; returns the assistant id. */
  beginTurn: (prompt: string, documents?: AttachedDocument[]) => string;
  applyEvent: (assistantId: string, ev: ChatEvent) => void;
  /** Ends a turn that did not finish with `done`/`error` from the server (abort, network drop). */
  endTurn: (
    assistantId: string,
    outcome: { status: 'aborted' } | { status: 'error'; error: ProtocolError },
  ) => void;
  /** Removes an assistant message and the user message before it (retry / regenerate). */
  dropTurn: (assistantId: string) => void;
  loadSession: (detail: SessionDetail) => void;
  openSources: (messageId: string, focus?: number | null) => void;
  closeSources: () => void;
  setHoveredSource: (value: { messageId: string; n: number } | null) => void;
}

function updateAssistant(
  messages: Message[],
  id: string,
  fn: (m: AssistantMessage) => AssistantMessage,
): Message[] {
  return messages.map((m) => (m.role === 'assistant' && m.id === id ? fn(m) : m));
}

/** Stored session → UI messages. Thoughts are ephemeral and never stored. */
function messagesFromSession(detail: SessionDetail): Message[] {
  const out: Message[] = [];
  let lastPrompt = '';
  for (const m of detail.messages) {
    if (m.role === 'user') {
      lastPrompt = m.text;
      out.push({ role: 'user', id: m.id, text: m.text });
    } else {
      const steps = m.steps ?? [];
      out.push({
        ...createAssistantMessage(m.id, lastPrompt),
        serverId: m.id,
        text: m.text,
        steps,
        timeline: steps.map((s) => ({ kind: 'step' as const, id: s.id })),
        cards: m.cards ?? [],
        sources: m.sources ?? [],
        suggestion: m.suggestion ?? null,
        status: 'done',
      });
    }
  }
  return out;
}

export const useChatStore = create<ChatState>()((set, get) => ({
  agentId: initialAgent(),
  sessionId: null,
  messages: [],
  streaming: false,
  suggestion: null,
  draft: '',
  attachments: [],
  attachmentError: null,
  sourcesPanel: null,
  hoveredSource: null,

  setAgent: (agentId) => {
    try {
      localStorage.setItem(AGENT_KEY, agentId);
    } catch {
      /* storage blocked */
    }
    if (agentId !== get().agentId) get().newChat();
    set({ agentId });
  },

  setDraft: (draft) => set({ draft }),

  addAttachment: (attachment) =>
    set((s) => ({ attachments: [...s.attachments, attachment], attachmentError: null })),
  updateAttachment: (key, patch) =>
    set((s) => ({ attachments: s.attachments.map((a) => (a.key === key ? { ...a, ...patch } : a)) })),
  removeAttachmentByKey: (key) =>
    set((s) => ({ attachments: s.attachments.filter((a) => a.key !== key), attachmentError: null })),
  clearAttachments: () => set({ attachments: [], attachmentError: null }),
  setAttachmentError: (error) => set({ attachmentError: error }),

  newChat: () =>
    set({
      sessionId: null,
      messages: [],
      streaming: false,
      suggestion: null,
      draft: '',
      attachments: [],
      attachmentError: null,
      sourcesPanel: null,
      hoveredSource: null,
    }),

  beginTurn: (prompt, documents = []) => {
    const assistantId = localId('a');
    set((s) => ({
      messages: [
        ...s.messages,
        { role: 'user', id: localId('u'), text: prompt, ...(documents.length > 0 ? { documents } : {}) },
        createAssistantMessage(assistantId, prompt, documents),
      ],
      streaming: true,
      suggestion: null,
    }));
    return assistantId;
  },

  applyEvent: (assistantId, ev) =>
    set((s) => {
      if (ev.type === 'session') {
        return { sessionId: ev.data.session_id };
      }
      const patch: Partial<ChatState> = {
        messages: updateAssistant(s.messages, assistantId, (m) => reduceAssistant(m, ev)),
      };
      if (ev.type === 'suggestion') patch.suggestion = ev.data.next_prompt || null;
      if (ev.type === 'done' || ev.type === 'error') patch.streaming = false;
      return patch;
    }),

  endTurn: (assistantId, outcome) =>
    set((s) => ({
      streaming: false,
      messages: updateAssistant(s.messages, assistantId, (m) => {
        if (m.status !== 'streaming') return m;
        const steps = m.steps.map((st) =>
          st.status === 'running' ? { ...st, status: 'error' as const } : st,
        );
        return outcome.status === 'aborted'
          ? { ...m, status: 'aborted', steps }
          : { ...m, status: 'error', error: outcome.error, steps };
      }),
    })),

  dropTurn: (assistantId) =>
    set((s) => {
      const i = s.messages.findIndex((m) => m.id === assistantId);
      if (i === -1) return {};
      const start = i > 0 && s.messages[i - 1].role === 'user' ? i - 1 : i;
      const sourcesPanel = s.sourcesPanel?.messageId === assistantId ? null : s.sourcesPanel;
      return { messages: [...s.messages.slice(0, start), ...s.messages.slice(i + 1)], sourcesPanel };
    }),

  loadSession: (detail) => {
    const messages = messagesFromSession(detail);
    const lastAssistant = [...messages].reverse().find((m): m is AssistantMessage => m.role === 'assistant');
    set({
      agentId: detail.agent_id || get().agentId,
      sessionId: detail.id,
      messages,
      streaming: false,
      suggestion: lastAssistant?.suggestion ?? null,
      sourcesPanel: null,
      hoveredSource: null,
    });
  },

  openSources: (messageId, focus = null) => set({ sourcesPanel: { messageId, focus } }),
  closeSources: () => set({ sourcesPanel: null, hoveredSource: null }),
  setHoveredSource: (hoveredSource) => set({ hoveredSource }),
}));
