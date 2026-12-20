import { AssistantMark } from '@/components/brand/AssistantMark';
import { Icon } from '@/components/ui/Icon';
import { Skeleton } from '@/components/ui/Skeleton';
import type { AssistantMessage } from '../types';
import { AnswerMarkdown } from './AnswerMarkdown';
import { CardRenderer } from './cards/CardRenderer';
import { ErrorCard } from './ErrorCard';
import { FollowUpChip } from './FollowUpChip';
import { MessageActions } from './MessageActions';
import { SourcesChips } from './SourcesChips';
import { ThinkingPanel } from './ThinkingPanel';

const NOT_FOUND =
  /\b(not found|couldn['’]t find|could not find|no (relevant )?information|isn['’]t covered|not covered)\b/i;

export interface AgentMessageProps {
  message: AssistantMessage;
  sessionId: string | null;
  isLast: boolean;
  busy: boolean;
  onRetry: (assistantId: string) => void;
  onSend: (text: string) => void;
}

/** Agent turn: assistant mark, Show thinking panel, streaming answer, errors, actions and follow-up. */
export function AgentMessage({ message, sessionId, isLast, busy, onRetry, onSend }: AgentMessageProps) {
  const streaming = message.status === 'streaming';
  const empty = message.text.length === 0;
  const notFound = message.status === 'done' && message.sources.length === 0 && NOT_FOUND.test(message.text);

  return (
    <div className="flex gap-3 sm:gap-4" aria-busy={streaming}>
      <div className="pt-0.5">
        <AssistantMark size={28} active={streaming} />
      </div>
      <div className="min-w-0 flex-1 pt-0.5">
        <ThinkingPanel message={message} />

        {streaming && empty && message.timeline.length === 0 && <Skeleton className="mt-1 max-w-xl" />}

        {message.cards.length > 0 && (
          <div className="mt-1">
            {message.cards.map((card) => (
              <CardRenderer key={`${card.kind}-${card.id}`} card={card} onSend={busy ? undefined : onSend} />
            ))}
          </div>
        )}

        {!empty &&
          (notFound ? (
            <div className="flex gap-3 rounded-card border border-outline-variant bg-surface-container-low px-4 py-3">
              <Icon name="info" size={20} className="mt-1 text-primary" />
              <AnswerMarkdown text={message.text} messageId={message.id} sources={message.sources} />
            </div>
          ) : (
            <AnswerMarkdown
              text={message.text}
              messageId={message.id}
              sources={message.sources}
              streaming={streaming}
            />
          ))}

        {!streaming && <SourcesChips sources={message.sources} messageId={message.id} />}

        {message.status === 'aborted' && (
          <p className="mt-2 text-sm italic text-on-surface-variant">You stopped this response.</p>
        )}

        {message.status === 'error' && message.error && (
          <ErrorCard error={message.error} canRetry={!busy} onRetry={() => onRetry(message.id)} />
        )}

        {(message.status === 'done' || (message.status === 'aborted' && !empty)) && (
          <MessageActions
            message={message}
            sessionId={sessionId}
            canRegenerate={!busy}
            onRegenerate={() => onRetry(message.id)}
          />
        )}

        {isLast && message.status === 'done' && message.suggestion && (
          <FollowUpChip suggestion={message.suggestion} onPick={onSend} disabled={busy} />
        )}
      </div>
    </div>
  );
}
