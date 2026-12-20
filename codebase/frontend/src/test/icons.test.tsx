import { render, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { hasIcon, Icon, resolvesIcon } from '@/components/ui/Icon';

// Every app component's source as text (Vite raw import), test files excluded.
const SOURCES = import.meta.glob<string>(['/src/**/*.tsx', '!/src/test/**'], {
  query: '?raw',
  import: 'default',
  eager: true,
});

/** Icon names written as literals in `name=` / `icon=` props or `icon:` fields, ternaries included. */
function iconNamesInSource(): Set<string> {
  const names = new Set<string>();
  const prop = /\b(?:name|icon)\s*[=:]\s*(?:"([a-z_]+)"|'([a-z_]+)'|\{([^}]*)\})/g;
  for (const text of Object.values(SOURCES)) {
    for (const m of text.matchAll(prop)) {
      if (m[1] || m[2]) names.add((m[1] || m[2])!);
      for (const lit of (m[3] ?? '').matchAll(/'([a-z_]+)'/g)) names.add(lit[1]!);
    }
  }
  return names;
}

describe('Icon', () => {
  it('maps every icon name used in the app (no silent fallback to the bot icon)', () => {
    // Names from props that are not icons (route names, element names) are filtered by shape: icons are snake_case.
    const candidates = [...iconNamesInSource()].filter((n) => /^[a-z]+(_[a-z]+)*$/.test(n));
    const notIcons = new Set(['button', 'submit', 'text', 'light', 'dark', 'system']);
    const missing = candidates.filter((n) => !notIcons.has(n) && !hasIcon(n));
    expect(missing).toEqual([]);
  });

  it('maps the agent-card icon the agents service sends', () => {
    expect(hasIcon('support_agent')).toBe(true);
  });

  it('resolves any Lucide icon name, snake_case or kebab-case, so new agents need no frontend change', () => {
    expect(resolvesIcon('shopping_cart')).toBe(true);
    expect(resolvesIcon('shopping-cart')).toBe(true);
    expect(resolvesIcon('receipt_long')).toBe(true); // common Material name, aliased
    expect(resolvesIcon('not_a_real_icon')).toBe(false);
  });

  it('loads a Lucide icon that is not in the static map on demand', async () => {
    const { container } = render(<Icon name="shopping_cart" size={20} />);
    await waitFor(() => expect(container.querySelector('svg')).not.toBeNull());
    expect(container.querySelector('svg')?.getAttribute('width')).toBe('20');
  });

  it('renders an unknown name as the neutral bot icon', () => {
    const { container } = render(<Icon name="not_a_real_icon" />);
    expect(container.querySelector('svg')?.getAttribute('class')).toContain('lucide-bot');
  });
});
