import clsx from 'clsx';
import { useContext, type ReactNode } from 'react';
import { Icon } from './Icon';
import { MenuContext } from './menuContext';

export interface MenuItemProps {
  icon?: string;
  children: ReactNode;
  description?: ReactNode;
  onSelect?: () => void;
  disabled?: boolean;
  checked?: boolean;
  destructive?: boolean;
}

export function MenuItem({
  icon,
  children,
  description,
  onSelect,
  disabled,
  checked,
  destructive,
}: MenuItemProps) {
  const { close } = useContext(MenuContext);
  return (
    <div
      role={checked === undefined ? 'menuitem' : 'menuitemradio'}
      tabIndex={disabled ? -1 : 0}
      aria-disabled={disabled || undefined}
      aria-checked={checked === undefined ? undefined : checked}
      onClick={() => {
        if (disabled) return;
        close();
        onSelect?.();
      }}
      onKeyDown={(e) => {
        if (disabled || (e.key !== 'Enter' && e.key !== ' ')) return;
        e.preventDefault();
        close();
        onSelect?.();
      }}
      className={clsx(
        'flex min-h-12 cursor-pointer items-center gap-3 px-4 py-2 text-sm outline-none transition-colors',
        'focus-visible:bg-accent/10 hover:bg-accent/8',
        disabled && 'cursor-default opacity-50 hover:bg-transparent',
        destructive ? 'text-on-error-container' : 'text-on-surface',
      )}
    >
      {icon && <Icon name={icon} size={20} className={destructive ? 'text-error' : 'text-muted-icon'} />}
      <div className="min-w-0 flex-1">
        <div className="font-medium">{children}</div>
        {description && <div className="text-xs leading-4 text-on-surface-variant">{description}</div>}
      </div>
      {checked === true && <Icon name="check" size={20} className="text-primary" />}
    </div>
  );
}
