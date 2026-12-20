import clsx from 'clsx';
import { Icon } from '@/components/ui/Icon';

const STATUS: Record<string, { label: string; icon: string; className: string }> = {
  proposed: {
    label: 'Proposed',
    icon: 'pending',
    className: 'border-primary bg-primary-container text-on-primary-container',
  },
  needs_clarification: {
    label: 'Needs clarification',
    icon: 'help',
    className: 'border-dashed border-outline bg-surface text-on-surface',
  },
  approved: {
    label: 'Approved',
    icon: 'check_circle',
    className: 'border-outline bg-surface text-on-surface',
  },
  rejected: {
    label: 'Rejected',
    icon: 'close',
    className: 'border-outline bg-surface text-on-surface',
  },
};

/** Proposal status as icon + text (never colour alone). Unknown statuses show their name. */
export function ProposalStatusBadge({ status }: { status: string }) {
  const meta = STATUS[status] ?? {
    label: status.replace(/_/g, ' '),
    icon: 'info',
    className: 'border-outline bg-surface text-on-surface',
  };
  return (
    <span
      data-status={status}
      className={clsx(
        'inline-flex shrink-0 items-center gap-1 rounded-chip border px-1.5 py-0.5 text-xs font-semibold',
        meta.className,
      )}
    >
      <Icon name={meta.icon} size={14} />
      {meta.label}
    </span>
  );
}
