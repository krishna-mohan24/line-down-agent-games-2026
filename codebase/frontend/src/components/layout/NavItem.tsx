import clsx from 'clsx';
import type { ReactNode } from 'react';
import { Icon } from '../ui/Icon';

export interface NavItemProps {
  icon?: string;
  /** Custom leading visual instead of an icon. */
  leading?: ReactNode;
  label: string;
  expanded: boolean;
  active?: boolean;
  onClick: () => void;
  className?: string;
}

/** One navigation row. In rail mode it collapses to its icon (the label stays as the accessible name). */
export function NavItem({ icon, leading, label, expanded, active, onClick, className }: NavItemProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      aria-current={active ? 'page' : undefined}
      title={expanded ? undefined : label}
      className={clsx(
        'relative flex h-10 items-center gap-3 rounded-control text-left text-sm transition-colors duration-200',
        expanded ? 'mx-3 pl-3 pr-2' : 'mx-auto w-12 justify-center',
        active
          ? 'bg-primary-container font-medium text-on-primary-container before:absolute before:inset-y-2 before:left-0 before:w-[3px] before:rounded-r-sm before:bg-accent'
          : 'text-on-surface hover:bg-on-surface/6',
        className,
      )}
    >
      {leading ??
        (icon && <Icon name={icon} size={22} className={active ? 'text-primary' : 'text-muted-icon'} />)}
      {expanded && <span className="truncate">{label}</span>}
    </button>
  );
}
