import clsx from 'clsx';
import logoForLight from '@/assets/brand/logo-miracle-dark.webp';
import logoForDark from '@/assets/brand/logo-miracle-light.png';

/**
 * Theme-aware Miracle logo, used exactly as supplied (sized only by height; never recolored or cropped).
 * Both images are in the DOM and CSS picks one via the `.dark` class, so there is no flash on theme change.
 */
export function MiracleLogo({ className }: { className?: string }) {
  return (
    <span className={clsx('inline-flex items-center', className)}>
      <img src={logoForLight} alt="Miracle" className="block h-full w-auto dark:hidden" draggable={false} />
      <img src={logoForDark} alt="Miracle" className="hidden h-full w-auto dark:block" draggable={false} />
    </span>
  );
}
