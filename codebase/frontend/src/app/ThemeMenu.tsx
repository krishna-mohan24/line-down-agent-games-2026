import clsx from 'clsx';
import { Icon } from '@/components/ui/Icon';
import { Menu } from '@/components/ui/Menu';
import { MenuDivider } from '@/components/ui/MenuDivider';
import { MenuItem } from '@/components/ui/MenuItem';
import { abortActiveStream } from '@/features/chat/hooks/useChatStream';
import { useAuthStore } from '@/features/auth/store';
import { useTheme, type ThemePreference } from './providers/themeContext';

const OPTIONS: Array<{ value: ThemePreference; label: string; icon: string }> = [
  { value: 'light', label: 'Light', icon: 'light_mode' },
  { value: 'dark', label: 'Dark', icon: 'dark_mode' },
  { value: 'system', label: 'System', icon: 'brightness_auto' },
];

/** "Settings & help" at the bottom of the nav: theme switch, shortcuts and sign out. */
export function ThemeMenu({ expanded }: { expanded: boolean }) {
  const { theme, setTheme } = useTheme();
  return (
    <Menu
      label="Settings and help"
      placement="top"
      trigger={(props) => (
        <button
          {...props}
          type="button"
          aria-label="Settings and help"
          title={expanded ? undefined : 'Settings and help'}
          className={clsx(
            'flex h-10 items-center gap-3 rounded-control text-sm text-on-surface transition-colors hover:bg-on-surface/6',
            expanded ? 'mx-3 pl-3 pr-4' : 'mx-auto w-12 justify-center',
          )}
        >
          <Icon name="settings" size={22} className="text-muted-icon" />
          {expanded && <span className="truncate">Settings &amp; help</span>}
        </button>
      )}
    >
      <div className="px-4 pb-1 pt-1 text-xs font-medium text-on-surface-variant">Theme</div>
      {OPTIONS.map((o) => (
        <MenuItem key={o.value} icon={o.icon} checked={theme === o.value} onSelect={() => setTheme(o.value)}>
          {o.label}
        </MenuItem>
      ))}
      <MenuDivider />
      <MenuItem icon="keyboard" disabled description="Ctrl/⌘ + Shift + O · Esc closes panels">
        Shortcuts
      </MenuItem>
      <MenuDivider />
      <MenuItem
        icon="logout"
        onSelect={() => {
          abortActiveStream();
          void useAuthStore.getState().signOut();
        }}
      >
        Sign out
      </MenuItem>
    </Menu>
  );
}
