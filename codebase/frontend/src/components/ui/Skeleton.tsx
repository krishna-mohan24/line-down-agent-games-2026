import clsx from 'clsx';

/** Shimmering placeholder lines shown before the first stream event. */
export function Skeleton({ lines = 3, className }: { lines?: number; className?: string }) {
  return (
    <div className={clsx('flex flex-col gap-2.5', className)} aria-hidden="true">
      {Array.from({ length: lines }, (_, i) => (
        <div
          key={i}
          className="skeleton-bar h-3.5 rounded-chip"
          style={{ width: i === lines - 1 ? '55%' : `${92 - i * 6}%` }}
        />
      ))}
    </div>
  );
}
