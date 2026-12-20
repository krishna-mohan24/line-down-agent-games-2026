import clsx from 'clsx';
import { motion } from 'motion/react';
import type { ReactNode } from 'react';

export const RAIL_WIDTH = 72;
export const DRAWER_WIDTH = 280;

/** Desktop navigation container whose width animates between a 72 px rail and a 280 px drawer. */
export function SideNav({
  expanded,
  children,
  className,
}: {
  expanded: boolean;
  children: ReactNode;
  className?: string;
}) {
  return (
    <motion.nav
      aria-label="Main"
      initial={false}
      animate={{ width: expanded ? DRAWER_WIDTH : RAIL_WIDTH }}
      transition={{ duration: 0.3, ease: [0.2, 0, 0, 1] }}
      className={clsx(
        'h-full shrink-0 flex-col overflow-hidden border-r border-outline-variant bg-surface-container',
        className,
      )}
    >
      {children}
    </motion.nav>
  );
}
