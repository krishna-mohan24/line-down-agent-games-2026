import clsx from 'clsx';
import { NavItem } from '@/components/layout/NavItem';
import { Icon } from '@/components/ui/Icon';
import type { AgentCard } from '@/lib/protocol';
import { RecentChats } from '@/features/history/RecentChats';
import { ThemeMenu } from './ThemeMenu';

export interface NavContentProps {
  expanded: boolean;
  pathname: string;
  agents: AgentCard[];
  currentAgentId: string;
  activeSessionId: string | null;
  onNewChat: () => void;
  onSelectAgent: (agentId: string) => void;
  onExplore: () => void;
  onOpenSession: (sessionId: string) => void;
  onDeletedActive: () => void;
}

const PINNED = 3;

/** Left navigation contents: New chat, Agents (pinned + Explore), Recent, Settings & help. */
export function NavContent(props: NavContentProps) {
  const { expanded, pathname, agents, currentAgentId, activeSessionId } = props;
  const onAgents = pathname.startsWith('/explore');

  return (
    <div className="flex h-full w-full flex-col pb-3 pt-3">
      <NavItem
        expanded={expanded}
        label="New chat"
        icon="edit_square"
        onClick={props.onNewChat}
        className={clsx(!expanded && 'mb-1')}
      />

      <div className={clsx('mt-4 min-h-0 flex-1', expanded ? 'overflow-y-auto' : 'overflow-hidden')}>
        {expanded && (
          <h2 className="px-6 pb-1 text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
            Agents
          </h2>
        )}
        <div className="flex flex-col gap-0.5">
          {agents.slice(0, PINNED).map((a) => (
            <NavItem
              key={a.id}
              expanded={expanded}
              label={a.name}
              leading={
                <span
                  className={clsx(
                    'flex h-7 w-7 shrink-0 items-center justify-center rounded-chip',
                    a.id === currentAgentId && !onAgents
                      ? 'bg-primary text-on-primary'
                      : 'border border-outline-variant bg-surface text-primary',
                  )}
                >
                  <Icon name={a.icon || 'smart_toy'} size={16} />
                </span>
              }
              onClick={() => props.onSelectAgent(a.id)}
            />
          ))}
          <NavItem
            expanded={expanded}
            label="Explore agents"
            icon="apps"
            active={onAgents}
            onClick={props.onExplore}
          />
        </div>

        {expanded && (
          <RecentChats
            activeId={onAgents ? null : activeSessionId}
            onOpen={props.onOpenSession}
            onDeletedActive={props.onDeletedActive}
          />
        )}
      </div>

      <div className="pt-2">
        <ThemeMenu expanded={expanded} />
      </div>
    </div>
  );
}
