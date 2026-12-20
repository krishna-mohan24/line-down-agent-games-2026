import { motion } from 'motion/react';
import { Icon } from '@/components/ui/Icon';
import type { StarterPrompt } from '@/lib/protocol';

const ICONS = ['lightbulb', 'explore', 'school', 'edit_note'];

/** Suggested prompts from the agent card (4 max). Clicking one sends it. */
export function SuggestionChips({
  prompts,
  onPick,
  disabled,
}: {
  prompts: StarterPrompt[];
  onPick: (prompt: string) => void;
  disabled?: boolean;
}) {
  if (prompts.length === 0) return null;
  return (
    <ul className="grid grid-cols-1 gap-2 min-[480px]:grid-cols-2" aria-label="Suggested prompts">
      {prompts.slice(0, 4).map((p, i) => (
        <motion.li
          key={`${p.title}-${i}`}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, delay: 0.2 + i * 0.06, ease: [0.2, 0, 0, 1] }}
        >
          <button
            type="button"
            disabled={disabled}
            onClick={() => onPick(p.prompt)}
            className="group flex h-full min-h-14 w-full items-center gap-3 rounded-card border border-outline-variant bg-surface px-4 py-3 text-left transition-colors hover:border-accent hover:bg-primary-container/40 disabled:opacity-50"
          >
            <Icon name={ICONS[i]} size={20} className="text-primary" />
            <span className="min-w-0">
              <span className="block text-sm font-medium text-on-surface">{p.title}</span>
              <span className="block truncate text-sm text-on-surface-variant">{p.prompt}</span>
            </span>
          </button>
        </motion.li>
      ))}
    </ul>
  );
}
