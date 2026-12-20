import { Icon } from '@/components/ui/Icon';
import { useChatStore } from '../store';
import type { Source } from '../types';

/** "N sources" button under an answer; opens the Sources panel. */
export function SourcesChips({ sources, messageId }: { sources: Source[]; messageId: string }) {
  const openSources = useChatStore((s) => s.openSources);
  if (sources.length === 0) return null;
  return (
    <button
      type="button"
      onClick={() => openSources(messageId)}
      className="mt-3 inline-flex h-9 items-center gap-2 rounded-control border border-outline-variant bg-surface pl-2 pr-3.5 text-sm font-medium text-on-surface-variant transition-colors hover:border-accent hover:text-primary animate-fade-in"
      aria-label={`Show ${sources.length} ${sources.length === 1 ? 'source' : 'sources'}`}
    >
      <span className="flex -space-x-1.5" aria-hidden="true">
        {sources.slice(0, 3).map((s) => (
          <span
            key={s.n}
            className="inline-flex h-6 w-6 items-center justify-center rounded-[4px] border border-outline-variant bg-surface-container text-[11px] text-primary ring-2 ring-surface"
          >
            {s.n}
          </span>
        ))}
      </span>
      {sources.length} {sources.length === 1 ? 'source' : 'sources'}
      <Icon name="chevron_right" size={18} />
    </button>
  );
}
