import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { Avatar } from '@/components/ui/Avatar';
import * as userId from '@/lib/userId';

describe('header avatar (BL-012)', () => {
  afterEach(cleanup);

  it('shows an icon and no letters or digits, with the same accessible label', () => {
    render(<Avatar label="Signed in anonymously" />);
    const avatar = screen.getByRole('img', { name: 'Signed in anonymously' });
    expect(avatar.getAttribute('title')).toBe('Signed in anonymously');
    expect(avatar.textContent ?? '').not.toMatch(/[A-Za-z0-9]/);
    expect(avatar.querySelector('svg')).toBeTruthy();
  });

  it('no longer computes initials from the anonymous id, which still keys chat sessions', () => {
    expect('userInitials' in userId).toBe(false);
    expect(userId.getUserId()).toMatch(/^anon-/);
  });
});
