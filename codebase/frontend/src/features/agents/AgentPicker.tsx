import { Icon } from '@/components/ui/Icon';
import { Menu } from '@/components/ui/Menu';
import { MenuDivider } from '@/components/ui/MenuDivider';
import { MenuItem } from '@/components/ui/MenuItem';
import type { AgentCard } from '@/lib/protocol';

export interface AgentPickerProps {
  agents: AgentCard[];
  currentId: string;
  onSelect: (agentId: string) => void;
  onExplore: () => void;
}

/** Top-bar agent switcher. Agents come from GET /agents/agents. */
export function AgentPicker({ agents, currentId, onSelect, onExplore }: AgentPickerProps) {
  const current = agents.find((a) => a.id === currentId);
  return (
    <Menu
      label="Choose an agent"
      trigger={(props, open) => (
        <button
          {...props}
          type="button"
          aria-label={`Agent: ${current?.name ?? currentId}. Change agent`}
          className="inline-flex h-10 max-w-full items-center gap-1 rounded-control px-2.5 text-lg font-medium text-heading transition-colors hover:bg-on-surface/6"
        >
          <span className="truncate">{current?.name ?? 'Miracle Assistant'}</span>
          <Icon
            name="arrow_drop_down"
            size={22}
            className={`text-on-surface-variant transition-transform duration-200 ${open ? 'rotate-180' : ''}`}
          />
        </button>
      )}
    >
      {agents.map((a) => (
        <MenuItem
          key={a.id}
          icon={a.icon || 'smart_toy'}
          checked={a.id === currentId}
          description={a.description}
          onSelect={() => onSelect(a.id)}
        >
          {a.name}
        </MenuItem>
      ))}
      {agents.length > 0 && <MenuDivider />}
      <MenuItem icon="apps" onSelect={onExplore}>
        Explore agents
      </MenuItem>
    </Menu>
  );
}
