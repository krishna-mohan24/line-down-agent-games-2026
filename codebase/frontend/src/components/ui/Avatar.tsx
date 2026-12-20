import { Icon } from './Icon';

/** Neutral user avatar: a person icon, never letters, so nothing on screen suggests a name or a sign-in (BL-012). */
export function Avatar({ label }: { label: string }) {
  return (
    <span
      role="img"
      aria-label={label}
      title={label}
      className="inline-flex h-8 w-8 select-none items-center justify-center rounded-full text-white"
      style={{ background: 'var(--brand-dark-blue)' }}
    >
      <Icon name="person" size={18} />
    </span>
  );
}
