import clsx from 'clsx';
import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from 'react';
import { Icon } from './Icon';

export interface ChipProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  icon?: string;
  selected?: boolean;
  children: ReactNode;
}

/** Outlined assist/suggestion chip with square-ish corners. */
export const Chip = forwardRef<HTMLButtonElement, ChipProps>(function Chip(
  { icon, selected, className, children, type = 'button', ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      className={clsx(
        'inline-flex h-9 max-w-full items-center gap-1.5 rounded-chip px-3.5 text-sm font-medium transition-colors duration-200',
        'disabled:pointer-events-none disabled:opacity-40',
        'border border-outline-variant text-on-surface-variant hover:border-primary hover:text-primary',
        selected && 'border-accent! bg-primary-container text-on-primary-container',
        className,
      )}
      {...rest}
    >
      {icon && <Icon name={icon} size={18} />}
      <span className="truncate">{children}</span>
    </button>
  );
});
