import clsx from 'clsx';
import { Icon } from '@/components/ui/Icon';
import type { ExposureVerdict } from '@/lib/protocol';
import { VERDICTS } from './exposure';

/**
 * Verdict as text + icon + colour (never colour alone). Brand tokens only:
 * exposed = error container, can't rule it out = dashed red outline, not exposed = primary container.
 */
const STYLE: Record<ExposureVerdict, string> = {
  exposed: 'border-error bg-error-container text-on-error-container',
  cannot_rule_out: 'border-dashed border-error bg-surface text-on-error-container',
  not_exposed: 'border-primary bg-primary-container text-on-primary-container',
};

const ICON_COLOR: Record<ExposureVerdict, string> = {
  exposed: 'text-error',
  cannot_rule_out: 'text-error',
  not_exposed: 'text-primary',
};

export function VerdictBadge({ verdict, size = 'md' }: { verdict: ExposureVerdict; size?: 'md' | 'sm' }) {
  const meta = VERDICTS[verdict];
  return (
    <span
      data-verdict={verdict}
      className={clsx(
        'inline-flex shrink-0 items-center gap-1.5 rounded-chip border font-semibold',
        size === 'md' ? 'border-2 px-2.5 py-1 text-sm' : 'px-1.5 py-0.5 text-xs',
        STYLE[verdict],
      )}
    >
      <Icon name={meta.icon} size={size === 'md' ? 18 : 14} filled className={ICON_COLOR[verdict]} />
      {meta.label}
    </span>
  );
}
