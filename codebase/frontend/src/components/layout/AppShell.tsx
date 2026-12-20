import type { ReactNode } from 'react';
import { MobileDrawer } from './MobileDrawer';
import { SideNav } from './SideNav';

export interface AppShellProps {
  /** Desktop: rail (false) or drawer (true). */
  navExpanded: boolean;
  mobileNavOpen: boolean;
  onCloseMobileNav: () => void;
  /** Nav contents; `expanded` tells it whether labels fit. */
  renderNav: (expanded: boolean) => ReactNode;
  topBar: ReactNode;
  children: ReactNode;
}

/** Page frame: left navigation (rail ↔ drawer on desktop, overlay drawer on mobile), top bar, content. */
export function AppShell({
  navExpanded,
  mobileNavOpen,
  onCloseMobileNav,
  renderNav,
  topBar,
  children,
}: AppShellProps) {
  return (
    <div className="flex h-dvh w-full overflow-hidden bg-background text-on-surface">
      <SideNav expanded={navExpanded} className="hidden md:flex">
        {renderNav(navExpanded)}
      </SideNav>
      <MobileDrawer open={mobileNavOpen} onClose={onCloseMobileNav}>
        {renderNav(true)}
      </MobileDrawer>
      <div className="flex min-w-0 flex-1 flex-col">
        {topBar}
        <main className="relative flex min-h-0 flex-1">{children}</main>
      </div>
    </div>
  );
}
