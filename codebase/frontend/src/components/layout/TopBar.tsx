import type { ReactNode } from 'react';
import { MiracleLogo } from '../brand/MiracleLogo';
import { IconButton } from '../ui/IconButton';

export interface TopBarProps {
  onMenu: () => void;
  menuLabel: string;
  onLogoClick?: () => void;
  /** Agent picker etc. */
  center?: ReactNode;
  /** Right side, e.g. the avatar. */
  end?: ReactNode;
}

/** Top app bar: menu toggle, Miracle logo (theme-aware), agent picker, and account area. */
export function TopBar({ onMenu, menuLabel, onLogoClick, center, end }: TopBarProps) {
  return (
    <header className="flex h-16 shrink-0 items-center border-b border-outline-variant gap-1 px-2 sm:gap-2 sm:px-3">
      <IconButton icon="menu" label={menuLabel} onClick={onMenu} />
      <button
        type="button"
        onClick={onLogoClick}
        aria-label="Miracle Assistant home"
        className="flex h-10 items-center rounded-control px-1.5"
      >
        <MiracleLogo className="h-6 sm:h-7" />
      </button>
      <div className="ml-1 min-w-0 flex-1">{center}</div>
      <div className="flex shrink-0 items-center gap-1">{end}</div>
    </header>
  );
}
