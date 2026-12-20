import type { Message } from '../types';
import { AgentMessage } from './AgentMessage';
import { UserMessage } from './UserMessage';

export interface MessageListProps {
  messages: Message[];
  sessionId: string | null;
  busy: boolean;
  onRetry: (assistantId: string) => void;
  onSend: (text: string) => void;
  onEdit: (text: string) => void;
}

export function MessageList({ messages, sessionId, busy, onRetry, onSend, onEdit }: MessageListProps) {
  return (
    <div className="flex flex-col gap-8" role="log" aria-label="Conversation" aria-live="off">
      {messages.map((m, i) =>
        m.role === 'user' ? (
          <UserMessage key={m.id} message={m} onEdit={onEdit} />
        ) : (
          <AgentMessage
            key={m.id}
            message={m}
            sessionId={sessionId}
            isLast={i === messages.length - 1}
            busy={busy}
            onRetry={onRetry}
            onSend={onSend}
          />
        ),
      )}
    </div>
  );
}
