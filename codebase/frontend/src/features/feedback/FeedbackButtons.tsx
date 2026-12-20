import { useState } from 'react';
import { IconButton } from '@/components/ui/IconButton';
import { toast } from '@/components/ui/toastStore';
import { postFeedback } from '@/lib/apiClient';
import { getUserId } from '@/lib/userId';

/** Thumbs up / down → POST /api/feedback. Disabled until the turn has a server message id and session. */
export function FeedbackButtons({
  sessionId,
  messageId,
}: {
  sessionId: string | null;
  messageId: string | null;
}) {
  const [rating, setRating] = useState<1 | -1 | null>(null);
  const [sending, setSending] = useState(false);
  const disabled = !sessionId || !messageId || sending;

  const rate = async (value: 1 | -1) => {
    if (!sessionId || !messageId || rating === value) return;
    const previous = rating;
    setRating(value);
    setSending(true);
    try {
      await postFeedback({
        session_id: sessionId,
        message_id: messageId,
        user_id: getUserId(),
        rating: value,
        comment: null,
      });
      toast('Thanks for the feedback');
    } catch {
      setRating(previous);
      toast("Couldn't send feedback. Try again.");
    } finally {
      setSending(false);
    }
  };

  return (
    <>
      <IconButton
        size="sm"
        icon="thumb_up"
        label="Good response"
        selected={rating === 1}
        aria-pressed={rating === 1}
        disabled={disabled}
        onClick={() => void rate(1)}
      />
      <IconButton
        size="sm"
        icon="thumb_down"
        label="Bad response"
        selected={rating === -1}
        aria-pressed={rating === -1}
        disabled={disabled}
        onClick={() => void rate(-1)}
      />
    </>
  );
}
