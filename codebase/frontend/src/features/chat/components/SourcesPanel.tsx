import clsx from 'clsx';
import { AnimatePresence, motion } from 'motion/react';
import { useEffect, useRef, type ReactNode } from 'react';
import { Icon } from '@/components/ui/Icon';
import { IconButton } from '@/components/ui/IconButton';
import { useChatStore } from '../store';
import type { AssistantMessage } from '../types';

function isWebUrl(url: string | null): url is string {
  return !!url && /^https?:\/\//i.test(url);
}

/** Host name for web links; the path itself for repo-relative sources such as "JUDGING.md". */
function originLabel(url: string | null): string {
  if (!url) return 'Knowledge base';
  if (!isWebUrl(url)) return url;
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url;
  }
}

interface SourceLinkProps {
  url: string | null;
  onFocus: () => void;
  onBlur: () => void;
  className: string;
  children: ReactNode;
}

/** A link for web sources; a focusable block for sources without a web URL. */
function SourceLink({ url, children, ...rest }: SourceLinkProps) {
  if (isWebUrl(url)) {
    return (
      <a href={url} target="_blank" rel="noopener noreferrer" {...rest}>
        {children}
      </a>
    );
  }
  return (
    <div tabIndex={0} {...rest}>
      {children}
    </div>
  );
}

/** Right-hand sheet listing the sources an answer used. Hovering one highlights its citation chips. */
export function SourcesPanel() {
  const panel = useChatStore((s) => s.sourcesPanel);
  const messages = useChatStore((s) => s.messages);
  const close = useChatStore((s) => s.closeSources);
  const setHovered = useChatStore((s) => s.setHoveredSource);
  const listRef = useRef<HTMLOListElement | null>(null);

  const message = panel
    ? messages.find((m): m is AssistantMessage => m.role === 'assistant' && m.id === panel.messageId)
    : undefined;
  const sources = message?.sources ?? [];
  const focus = panel?.focus ?? null;

  useEffect(() => {
    if (focus === null) return;
    listRef.current
      ?.querySelector<HTMLElement>(`[data-source="${focus}"]`)
      ?.scrollIntoView({ block: 'nearest' });
  }, [focus, panel?.messageId]);

  return (
    <AnimatePresence>
      {panel && message && (
        <motion.aside
          key="sources"
          aria-label="Sources"
          initial={{ x: '100%' }}
          animate={{ x: 0 }}
          exit={{ x: '100%' }}
          transition={{ duration: 0.32, ease: [0.2, 0, 0, 1] }}
          className="fixed inset-y-0 right-0 z-30 flex w-full flex-col border-l border-outline-variant bg-surface-container-low shadow-menu sm:w-[380px]"
        >
          <div className="flex h-16 shrink-0 items-center justify-between pl-5 pr-2">
            <h2 className="text-lg font-semibold text-heading">Sources</h2>
            <IconButton icon="close" label="Close sources" onClick={close} />
          </div>
          {sources.length === 0 ? (
            <p className="px-5 text-sm text-on-surface-variant">This answer has no sources.</p>
          ) : (
            <ol ref={listRef} className="flex-1 space-y-2 overflow-y-auto px-3 pb-6">
              {sources.map((s) => (
                <li
                  key={s.n}
                  data-source={s.n}
                  onMouseEnter={() => setHovered({ messageId: message.id, n: s.n })}
                  onMouseLeave={() => setHovered(null)}
                  className={clsx(
                    'rounded-card border p-3 transition-colors',
                    focus === s.n
                      ? 'border-accent bg-primary-container/60'
                      : 'border-outline-variant bg-surface hover:border-outline',
                  )}
                >
                  <SourceLink
                    url={s.url}
                    onFocus={() => setHovered({ messageId: message.id, n: s.n })}
                    onBlur={() => setHovered(null)}
                    className="group block rounded-control"
                  >
                    <div className="mb-1 flex items-center gap-2 text-xs text-on-surface-variant">
                      <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-[4px] border border-outline-variant bg-surface px-1.5 font-medium text-primary">
                        {s.n}
                      </span>
                      <span className="truncate">{originLabel(s.url)}</span>
                      {isWebUrl(s.url) && (
                        <Icon
                          name="open_in_new"
                          size={14}
                          className="ml-auto opacity-0 group-hover:opacity-100"
                        />
                      )}
                    </div>
                    <div className="text-sm font-medium text-on-surface group-hover:underline">{s.title}</div>
                    {s.snippet && (
                      <p className="mt-1 line-clamp-3 text-sm text-on-surface-variant">{s.snippet}</p>
                    )}
                  </SourceLink>
                </li>
              ))}
            </ol>
          )}
        </motion.aside>
      )}
    </AnimatePresence>
  );
}
