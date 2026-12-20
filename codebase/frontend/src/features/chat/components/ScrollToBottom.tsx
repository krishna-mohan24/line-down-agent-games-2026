import { AnimatePresence, motion } from 'motion/react';
import { Icon } from '@/components/ui/Icon';

/** Floating "jump to latest" button shown when the user has scrolled up. */
export function ScrollToBottom({ visible, onClick }: { visible: boolean; onClick: () => void }) {
  return (
    <AnimatePresence>
      {visible && (
        <motion.button
          type="button"
          aria-label="Scroll to latest message"
          title="Scroll to latest message"
          onClick={onClick}
          initial={{ opacity: 0, y: 8, scale: 0.9 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 8, scale: 0.9 }}
          transition={{ duration: 0.2, ease: [0.2, 0, 0, 1] }}
          className="absolute -top-14 left-1/2 z-10 flex h-10 w-10 -translate-x-1/2 items-center justify-center rounded-control border border-outline-variant bg-surface text-primary shadow-menu hover:border-accent"
        >
          <Icon name="arrow_downward" size={20} />
        </motion.button>
      )}
    </AnimatePresence>
  );
}
