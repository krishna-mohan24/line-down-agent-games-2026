import clsx from 'clsx';
import type { ButtonHTMLAttributes } from 'react';

export interface TextButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'text' | 'tonal';
}

export function TextButton({ variant = 'text', className, type = 'button', ...rest }: TextButtonProps) {
  return (
    <button
      type={type}
      className={clsx(
        'inline-flex h-10 items-center justify-center gap-2 rounded-control px-4 text-sm font-medium transition-colors',
        'disabled:pointer-events-none disabled:opacity-40',
        variant === 'text' && 'text-primary hover:bg-accent/10 hover:text-primary-hover',
        variant === 'tonal' &&
          'border border-accent/40 bg-primary-container text-on-primary-container hover:border-primary hover:text-primary-hover',
        className,
      )}
      {...rest}
    />
  );
}
