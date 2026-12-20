import clsx from 'clsx';
import { useState } from 'react';
import { Dialog } from '@/components/ui/Dialog';
import { IconButton } from '@/components/ui/IconButton';
import { Menu } from '@/components/ui/Menu';
import { MenuItem } from '@/components/ui/MenuItem';
import { TextButton } from '@/components/ui/TextButton';
import { toast } from '@/components/ui/toastStore';
import { truncate } from '@/lib/format';
import type { SessionSummary } from '@/lib/protocol';
import { useHistoryStore } from './store';

export interface RecentChatsProps {
  activeId: string | null;
  onOpen: (sessionId: string) => void;
  /** Called after the active conversation was deleted. */
  onDeletedActive: () => void;
}

/** "Recent" list in the drawer, from GET /agents/sessions (newest first), with delete. */
export function RecentChats({ activeId, onOpen, onDeletedActive }: RecentChatsProps) {
  const items = useHistoryStore((s) => s.items);
  const loading = useHistoryStore((s) => s.loading);
  const error = useHistoryStore((s) => s.error);
  const remove = useHistoryStore((s) => s.remove);
  const [pending, setPending] = useState<SessionSummary | null>(null);

  const confirmDelete = async () => {
    const target = pending;
    setPending(null);
    if (!target) return;
    try {
      await remove(target.id);
      toast('Chat deleted');
      if (target.id === activeId) onDeletedActive();
    } catch {
      toast("Couldn't delete the chat");
    }
  };

  return (
    <section aria-label="Recent chats" className="mt-4 min-h-0">
      <h2 className="px-6 pb-1 text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
        Recent
      </h2>
      {loading && items.length === 0 && <p className="px-6 py-2 text-xs text-on-surface-variant">Loading…</p>}
      {error && items.length === 0 && (
        <p className="px-6 py-2 text-xs text-on-surface-variant">Chats unavailable</p>
      )}
      {!loading && !error && items.length === 0 && (
        <p className="px-6 py-2 text-xs text-on-surface-variant">Your chats will show up here</p>
      )}
      <ul className="space-y-0.5">
        {items.map((item) => {
          const active = item.id === activeId;
          return (
            <li
              key={item.id}
              className={clsx(
                'group/recent relative mx-3 flex h-9 items-center rounded-control transition-colors',
                active
                  ? 'bg-primary-container font-medium text-on-primary-container before:absolute before:inset-y-2 before:left-0 before:w-[3px] before:rounded-r-sm before:bg-accent'
                  : 'hover:bg-on-surface/6',
              )}
            >
              <button
                type="button"
                onClick={() => onOpen(item.id)}
                aria-current={active ? 'page' : undefined}
                title={item.title}
                className="h-full min-w-0 flex-1 truncate rounded-control pl-3 text-left text-sm"
              >
                {truncate(item.title || 'Untitled chat', 48)}
              </button>
              <Menu
                label="Chat options"
                align="end"
                trigger={(props, open) => (
                  <IconButton
                    {...props}
                    size="sm"
                    icon="more_vert"
                    label={`Options for ${item.title || 'chat'}`}
                    className={clsx(
                      'mr-0.5 opacity-0 focus-visible:opacity-100 group-hover/recent:opacity-100',
                      (open || active) && 'opacity-100',
                    )}
                  />
                )}
              >
                <MenuItem icon="delete" destructive onSelect={() => setPending(item)}>
                  Delete
                </MenuItem>
              </Menu>
            </li>
          );
        })}
      </ul>
      <Dialog
        open={pending !== null}
        onClose={() => setPending(null)}
        title="Delete chat?"
        actions={
          <>
            <TextButton onClick={() => setPending(null)}>Cancel</TextButton>
            <TextButton onClick={() => void confirmDelete()}>Delete</TextButton>
          </>
        }
      >
        This deletes “{pending ? truncate(pending.title || 'Untitled chat', 60) : ''}” and its messages. You
        can’t undo this.
      </Dialog>
    </section>
  );
}
