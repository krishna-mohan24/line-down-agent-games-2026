import { useCallback } from 'react';
import { useNavigate } from 'react-router';
import { streamChat } from '@/lib/agentsClient';
import { HttpError } from '@/lib/http';
import { getUserId } from '@/lib/userId';
import { useHistoryStore } from '@/features/history/store';
import { useChatStore } from '../store';
import { DOCUMENT_PROMPT } from '../attachDocument';
import type { AttachedDocument, ProtocolError } from '../types';

const MAX_MESSAGE = 4000;

// One stream at a time for the whole app, shared by every component that uses the hook.
let current: AbortController | null = null;

const CONNECTION_LOST: ProtocolError = { code: 'network', message: 'Connection lost', retryable: true };

/** Drives one chat turn: optimistic messages, SSE events → store, abort, retry. */
export function useChatStream() {
  const navigate = useNavigate();

  /**
   * Send a turn. Documents come from the composer's ready attachments (or, for retry, from the earlier turn);
   * with a document the text may be empty, and a default prompt is sent.
   */
  const send = useCallback(
    async (raw: string | null | undefined, resendArg?: AttachedDocument[]) => {
      const resend = Array.isArray(resendArg) ? resendArg : undefined;
      const store = useChatStore.getState();
      if (store.streaming) return;
      if (!resend && store.attachments.some((a) => a.status === 'uploading')) return;
      const documents: AttachedDocument[] =
        resend ??
        store.attachments.flatMap((a) =>
          a.status === 'ready' && a.documentId ? [{ id: a.documentId, name: a.name }] : [],
        );
      // `raw` can arrive missing when `send` is used as a bare callback (e.g. an effect cleanup or an event handler).
      const typed = typeof raw === 'string' ? raw : '';
      const text = typed.trim().slice(0, MAX_MESSAGE) || (documents.length > 0 ? DOCUMENT_PROMPT : '');
      if (!text) return;

      store.setDraft('');
      if (!resend) store.clearAttachments();
      const assistantId = store.beginTurn(text, documents);
      const controller = new AbortController();
      current = controller;
      const { agentId } = store;
      let isNewSession = store.sessionId === null;

      try {
        await streamChat(
          {
            agent_id: agentId,
            session_id: store.sessionId,
            user_id: getUserId(),
            message: text,
            ...(documents.length > 0 ? { document_ids: documents.map((d) => d.id) } : {}),
          },
          (ev) => {
            useChatStore.getState().applyEvent(assistantId, ev);
            if (ev.type === 'session' && isNewSession) {
              isNewSession = false;
              navigate(`/c/${encodeURIComponent(ev.data.session_id)}`);
              void useHistoryStore.getState().refresh(agentId);
            }
          },
          controller.signal,
        );
        // No-op after `done`/`error`; otherwise the stream closed early, i.e. a dropped connection.
        useChatStore.getState().endTurn(assistantId, { status: 'error', error: CONNECTION_LOST });
      } catch (e) {
        const { endTurn } = useChatStore.getState();
        if (controller.signal.aborted) endTurn(assistantId, { status: 'aborted' });
        else if (e instanceof HttpError)
          endTurn(assistantId, {
            status: 'error',
            error: { code: e.code, message: e.message, retryable: e.retryable },
          });
        else endTurn(assistantId, { status: 'error', error: CONNECTION_LOST });
      } finally {
        if (current === controller) current = null;
      }
    },
    [navigate],
  );

  /** Re-run the prompt of an assistant message, replacing it locally (retry after error, regenerate). */
  const retry = useCallback(
    (assistantId: string) => {
      const store = useChatStore.getState();
      const msg = store.messages.find((m) => m.id === assistantId);
      if (!msg || msg.role !== 'assistant' || store.streaming) return;
      store.dropTurn(assistantId);
      void send(msg.prompt, msg.documents.length > 0 ? msg.documents : undefined);
    },
    [send],
  );

  return { send, stop: abortActiveStream, retry };
}

/** Abort any in-flight stream (used when starting a new chat or switching sessions). */
export function abortActiveStream(): void {
  current?.abort();
}
