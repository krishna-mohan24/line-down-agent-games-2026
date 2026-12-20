import clsx from 'clsx';
import { forwardRef, type ButtonHTMLAttributes } from 'react';
import { Icon } from './Icon';

export interface IconButtonProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children'> {
  icon: string;
  /** Required: icon-only buttons need an accessible name. Also shown as the tooltip. */
  label: string;
  size?: 'sm' | 'md';
  /** Toggled-on look (light-blue tint, filled icon). */
  selected?: boolean;
}

const sizes = { sm: 'h-8 w-8', md: 'h-10 w-10' } as const;
const iconSizes = { sm: 18, md: 22 } as const;

export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton(
  { icon, label, size = 'md', selected, className, type = 'button', ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      aria-label={label}
      title={label}
      className={clsx(
        'relative inline-flex shrink-0 items-center justify-center rounded-control transition-colors duration-200',
        'disabled:pointer-events-none disabled:opacity-40',
        sizes[size],
        selected
          ? 'bg-primary-container text-on-primary-container'
          : 'text-on-surface-variant hover:bg-on-surface/6 hover:text-primary active:bg-on-surface/10',
        className,
      )}
      {...rest}
    >
      <Icon name={icon} size={iconSizes[size]} filled={selected} />
    </button>
  );
});
