import { AnimatePresence, motion } from 'motion/react';
import { useEffect, type ReactNode } from 'react';
import { DRAWER_WIDTH } from './SideNav';

/** Overlay navigation drawer for small screens. Esc or a scrim tap closes it. */
export function MobileDrawer({
  open,
  onClose,
  children,
}: {
  open: boolean;
  onClose: () => void;
  children: ReactNode;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-40 md:hidden">
          <motion.div
            className="absolute inset-0 bg-scrim"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
          />
          <motion.nav
            aria-label="Main"
            className="absolute inset-y-0 left-0 flex max-w-[85vw] flex-col border-r border-outline-variant bg-surface-container shadow-menu"
            style={{ width: DRAWER_WIDTH }}
            initial={{ x: -DRAWER_WIDTH }}
            animate={{ x: 0 }}
            exit={{ x: -DRAWER_WIDTH }}
            transition={{ duration: 0.3, ease: [0.2, 0, 0, 1] }}
          >
            {children}
          </motion.nav>
        </div>
      )}
    </AnimatePresence>
  );
}
