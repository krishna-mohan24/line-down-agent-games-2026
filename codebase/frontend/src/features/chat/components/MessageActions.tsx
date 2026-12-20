import { useState } from 'react';
import { Dialog } from '@/components/ui/Dialog';
import { IconButton } from '@/components/ui/IconButton';
import { Menu } from '@/components/ui/Menu';
import { MenuItem } from '@/components/ui/MenuItem';
import { TextButton } from '@/components/ui/TextButton';
import { FeedbackButtons } from '@/features/feedback/FeedbackButtons';
import { copyText } from '../copyText';
import type { AssistantMessage } from '../types';
import { DiagnosticInfo } from './DiagnosticInfo';

export interface MessageActionsProps {
  message: AssistantMessage;
  sessionId: string | null;
  onRegenerate: () => void;
  canRegenerate: boolean;
}

/** Row under a finished answer: feedback, copy, regenerate, more → diagnostic info. */
export function MessageActions({ message, sessionId, onRegenerate, canRegenerate }: MessageActionsProps) {
  const [diagOpen, setDiagOpen] = useState(false);

  return (
    <div className="-ml-1.5 mt-2 flex items-center gap-0.5 animate-fade-in">
      <FeedbackButtons sessionId={sessionId} messageId={message.serverId} />
      <IconButton
        size="sm"
        icon="content_copy"
        label="Copy response"
        onClick={() => void copyText(message.text)}
        disabled={!message.text}
      />
      <IconButton
        size="sm"
        icon="refresh"
        label="Regenerate response"
        onClick={onRegenerate}
        disabled={!canRegenerate}
      />
      <Menu
        label="More options"
        trigger={(props) => <IconButton {...props} size="sm" icon="more_vert" label="More options" />}
      >
        <MenuItem icon="info" onSelect={() => setDiagOpen(true)}>
          Show diagnostic info
        </MenuItem>
      </Menu>
      <Dialog
        open={diagOpen}
        onClose={() => setDiagOpen(false)}
        title="Diagnostic info"
        actions={<TextButton onClick={() => setDiagOpen(false)}>Close</TextButton>}
      >
        <DiagnosticInfo message={message} sessionId={sessionId} />
      </Dialog>
    </div>
  );
}
