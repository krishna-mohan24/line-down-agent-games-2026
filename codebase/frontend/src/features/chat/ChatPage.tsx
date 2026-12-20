import { useEffect, useState } from 'react';
import { useParams } from 'react-router';
import { getSession } from '@/lib/agentsClient';
import { getUserId } from '@/lib/userId';
import { IconButton } from '@/components/ui/IconButton';
import { Spinner } from '@/components/ui/Spinner';
import { TextButton } from '@/components/ui/TextButton';
import { useAgentsStore } from '@/features/agents/store';
import { attachDocument, removeAttachment } from './attachDocument';
import { ActivityPanel } from './components/ActivityPanel';
import { Composer } from './components/Composer';
import { Greeting } from './components/Greeting';
import { MessageList } from './components/MessageList';
import { ScrollToBottom } from './components/ScrollToBottom';
import { SourcesPanel } from './components/SourcesPanel';
import { SuggestionChips } from './components/SuggestionChips';
import { abortActiveStream, useChatStream } from './hooks/useChatStream';
import { useStickToBottom } from './hooks/useStickToBottom';
import { useChatStore } from './store';

/** Home ("/") and conversation ("/c/:sessionId") view. */
export function ChatPage() {
  const { sessionId: routeId } = useParams();
  const messages = useChatStore((s) => s.messages);
  const sessionId = useChatStore((s) => s.sessionId);
  const streaming = useChatStore((s) => s.streaming);
  const suggestion = useChatStore((s) => s.suggestion);
  const draft = useChatStore((s) => s.draft);
  const setDraft = useChatStore((s) => s.setDraft);
  const attachments = useChatStore((s) => s.attachments);
  const attachmentError = useChatStore((s) => s.attachmentError);
  const agentId = useChatStore((s) => s.agentId);
  const agent = useAgentsStore((s) => s.agents.find((a) => a.id === agentId));
  const { send, stop, retry } = useChatStream();
  const { containerRef, contentRef, atBottom, scrollToBottom } = useStickToBottom<
    HTMLDivElement,
    HTMLDivElement
  >();
  const [loadError, setLoadError] = useState<{ id: string; message: string } | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [activityOpen, setActivityOpen] = useState(false);

  // Route → store: load a stored conversation, or reset when we land on "/" with an old one showing.
  useEffect(() => {
    const s = useChatStore.getState();
    if (!routeId) {
      if (s.sessionId && !s.streaming) s.newChat();
      return;
    }
    if (routeId === s.sessionId) return;
    abortActiveStream();
    let cancelled = false;
    getSession(routeId, getUserId(), s.agentId)
      .then((detail) => {
        if (cancelled) return;
        useChatStore.getState().loadSession(detail);
        setLoadError(null);
        requestAnimationFrame(() => scrollToBottom('auto'));
      })
      .catch((e: unknown) => {
        if (!cancelled)
          setLoadError({ id: routeId, message: e instanceof Error ? e.message : 'Could not load chat' });
      });
    return () => {
      cancelled = true;
    };
  }, [routeId, reloadKey, scrollToBottom]);

  const loading = Boolean(routeId) && routeId !== sessionId && loadError?.id !== routeId;
  const failed = Boolean(routeId) && loadError?.id === routeId && routeId !== sessionId;
  const isHome = messages.length === 0 && !loading && !failed;

  const onSend = (text: string) => {
    scrollToBottom('auto');
    void send(text);
  };

  const onEdit = (text: string) => {
    setDraft(text);
    document.getElementById('composer-input')?.focus();
  };

  return (
    <div className="relative flex min-w-0 flex-1 flex-col">
      {sessionId && (
        <div className="absolute right-3 top-2 z-10">
          <IconButton icon="analytics" label="AI Activity" onClick={() => setActivityOpen((o) => !o)} />
        </div>
      )}
      <div ref={containerRef} className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
        <div
          ref={contentRef}
          className="mx-auto flex min-h-full w-full max-w-[800px] flex-col px-4 pb-10 pt-2 sm:px-6"
        >
          {loading && (
            <div className="flex flex-1 items-center justify-center">
              <Spinner size={28} label="Loading conversation" />
            </div>
          )}
          {failed && loadError && (
            <div className="flex flex-1 flex-col items-center justify-center gap-3 text-center" role="alert">
              <p className="text-on-surface-variant">{loadError.message}</p>
              <TextButton
                variant="tonal"
                onClick={() => {
                  setLoadError(null);
                  setReloadKey((k) => k + 1);
                }}
              >
                Try again
              </TextButton>
            </div>
          )}
          {isHome && (
            <div className="flex flex-1 flex-col justify-center gap-10 py-6 sm:py-10">
              <Greeting />
              <SuggestionChips prompts={agent?.starter_prompts ?? []} onPick={onSend} disabled={streaming} />
            </div>
          )}
          {!loading && !failed && messages.length > 0 && (
            <MessageList
              messages={messages}
              sessionId={sessionId}
              busy={streaming}
              onRetry={retry}
              onSend={onSend}
              onEdit={onEdit}
            />
          )}
        </div>
      </div>

      <div className="relative mx-auto w-full max-w-[800px] px-3 pb-[max(0.5rem,env(safe-area-inset-bottom))] sm:px-6">
        <ScrollToBottom visible={!atBottom && !isHome} onClick={() => scrollToBottom()} />
        <Composer
          value={draft}
          onChange={setDraft}
          onSend={onSend}
          onStop={stop}
          streaming={streaming}
          suggestion={suggestion}
          tools={agent?.tools ?? []}
          attachments={attachments}
          attachmentError={attachmentError}
          onAttach={(file) => void attachDocument(file)}
          onRemoveAttachment={removeAttachment}
          autoFocus
        />
        <p className="px-4 py-2 text-center text-xs text-on-surface-variant">
          Miracle Assistant can make mistakes, so double-check it.
        </p>
      </div>

      <SourcesPanel />
      <ActivityPanel
        open={activityOpen}
        sessionId={sessionId}
        refreshKey={streaming}
        onClose={() => setActivityOpen(false)}
      />
    </div>
  );
}
