import clsx from 'clsx';
import { AnimatePresence, motion } from 'motion/react';
import { Icon } from '@/components/ui/Icon';

/** One button that morphs between Send and Stop. */
export function SendStopButton({
  streaming,
  canSend,
  onSend,
  onStop,
}: {
  streaming: boolean;
  canSend: boolean;
  onSend: () => void;
  onStop: () => void;
}) {
  const active = streaming || canSend;
  return (
    <button
      type="button"
      aria-label={streaming ? 'Stop response' : 'Send message'}
      title={streaming ? 'Stop response' : 'Send message'}
      disabled={!active}
      onClick={streaming ? onStop : onSend}
      className={clsx(
        'relative inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-control transition-colors duration-200',
        active ? 'bg-primary text-on-primary hover:bg-primary-hover' : 'text-muted-icon/60',
      )}
    >
      <AnimatePresence initial={false} mode="popLayout">
        <motion.span
          key={streaming ? 'stop' : 'send'}
          initial={{ scale: 0.4, opacity: 0, rotate: -90 }}
          animate={{ scale: 1, opacity: 1, rotate: 0 }}
          exit={{ scale: 0.4, opacity: 0, rotate: 90 }}
          transition={{ duration: 0.2, ease: [0.2, 0, 0, 1] }}
          className="inline-flex"
        >
          <Icon name={streaming ? 'stop' : 'send'} size={20} filled={streaming} />
        </motion.span>
      </AnimatePresence>
    </button>
  );
}
