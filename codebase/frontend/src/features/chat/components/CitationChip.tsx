import clsx from 'clsx';
import { useChatStore } from '../store';

/** Inline [n] citation. Opens the Sources panel focused on source n; highlights when that source is hovered. */
export function CitationChip({ n, messageId, title }: { n: number; messageId: string; title?: string }) {
  const openSources = useChatStore((s) => s.openSources);
  const highlighted = useChatStore(
    (s) => s.hoveredSource?.messageId === messageId && s.hoveredSource.n === n,
  );
  return (
    <button
      type="button"
      className={clsx(
        'mx-0.5 inline-flex h-[18px] min-w-[18px] translate-y-[-1px] items-center justify-center rounded-[4px] px-1.5 align-middle text-[11px] font-medium leading-none transition-colors duration-150',
        highlighted
          ? 'bg-primary text-on-primary'
          : 'border border-outline-variant bg-surface text-primary hover:border-accent hover:bg-primary-container hover:text-on-primary-container',
      )}
      aria-label={title ? `Source ${n}: ${title}` : `Source ${n}`}
      title={title}
      onClick={() => openSources(messageId, n)}
    >
      {n}
    </button>
  );
}
