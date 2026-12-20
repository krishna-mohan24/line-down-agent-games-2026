import { motion } from 'motion/react';
import { Icon } from '@/components/ui/Icon';
import { TextButton } from '@/components/ui/TextButton';
import type { AgentCard } from '@/lib/protocol';

/** One agent in the gallery grid. */
export function AgentCardView({
  agent,
  index,
  current,
  onOpen,
}: {
  agent: AgentCard;
  index: number;
  current: boolean;
  onOpen: () => void;
}) {
  return (
    <motion.article
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, delay: index * 0.05, ease: [0.2, 0, 0, 1] }}
      className="flex flex-col rounded-card border border-outline-variant bg-surface p-5 transition-colors hover:border-accent"
    >
      <div className="mb-4 flex items-center gap-3">
        <span className="flex h-12 w-12 items-center justify-center rounded-control border border-accent/30 bg-primary-container text-primary">
          <Icon name={agent.icon || 'smart_toy'} size={26} />
        </span>
        <div className="min-w-0">
          <h2 className="truncate text-lg font-semibold text-heading">{agent.name}</h2>
          <p className="truncate text-xs text-on-surface-variant">{agent.tools.length} tools</p>
        </div>
      </div>
      <p className="line-clamp-3 flex-1 text-sm text-on-surface-variant">{agent.description}</p>
      <div className="mt-5 flex items-center justify-between">
        {current ? <span className="text-xs font-medium text-primary">Current agent</span> : <span />}
        <TextButton variant="tonal" onClick={onOpen} aria-label={`Open ${agent.name}`}>
          Open
        </TextButton>
      </div>
    </motion.article>
  );
}
