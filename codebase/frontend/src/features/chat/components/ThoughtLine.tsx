import { motion } from 'motion/react';
import type { Thought } from '../types';

/** One narrated plan line in the thinking timeline. */
export function ThoughtLine({ thought }: { thought: Thought }) {
  return (
    <motion.li
      initial={{ opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: [0.2, 0, 0, 1] }}
      className="relative flex gap-3 py-1.5 text-sm leading-5 text-on-surface-variant"
    >
      <span className="relative z-10 flex w-6 shrink-0 justify-center pt-1.5" aria-hidden="true">
        <span className="h-2 w-2 rounded-full bg-outline ring-4 ring-background" />
      </span>
      <span>{thought.text}</span>
    </motion.li>
  );
}
