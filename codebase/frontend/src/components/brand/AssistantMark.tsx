import clsx from 'clsx';
import { Bot } from 'lucide-react';

export interface AssistantMarkProps {
  size?: number;
  /** A Light Blue ring pulses while a turn is streaming; settles when done. */
  active?: boolean;
  className?: string;
}

/** The assistant's avatar: a neutral stroke Bot icon in a square-cornered, bordered tile. */
export function AssistantMark({ size = 28, active = false, className }: AssistantMarkProps) {
  return (
    <span
      aria-hidden="true"
      style={{ width: size, height: size }}
      className={clsx(
        'inline-flex shrink-0 items-center justify-center rounded-chip border border-outline-variant bg-surface text-primary transition-colors duration-300',
        active && 'assistant-mark-active',
        className,
      )}
    >
      <Bot size={Math.round(size * 0.64)} strokeWidth={1.75} />
    </span>
  );
}
