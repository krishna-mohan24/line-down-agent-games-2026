import { fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { Composer } from '@/features/chat/components/Composer';

const SUGGESTION = 'What trust features do judges look for?';

function Harness({ initial = '', onSend = () => {} }: { initial?: string; onSend?: (t: string) => void }) {
  const [value, setValue] = useState(initial);
  return (
    <Composer
      value={value}
      onChange={setValue}
      onSend={onSend}
      onStop={() => {}}
      streaming={false}
      suggestion={SUGGESTION}
    />
  );
}

function textbox(): HTMLTextAreaElement {
  return screen.getByRole('textbox', { name: 'Message Miracle Assistant' }) as HTMLTextAreaElement;
}

describe('Composer suggested placeholder', () => {
  it('shows the suggestion and a "Tab to use" hint, and Tab accepts it into the empty composer', () => {
    render(<Harness />);
    expect(screen.getByText(SUGGESTION)).toBeTruthy();
    expect(screen.getByText(/to use/)).toBeTruthy();

    const box = textbox();
    box.focus();
    fireEvent.keyDown(box, { key: 'Tab' });
    expect(box.value).toBe(SUGGESTION);
  });

  it('accepts with ArrowRight too', () => {
    render(<Harness />);
    const box = textbox();
    fireEvent.keyDown(box, { key: 'ArrowRight' });
    expect(box.value).toBe(SUGGESTION);
  });

  it('does not replace text the user already typed', () => {
    render(<Harness initial="my own question" />);
    const box = textbox();
    fireEvent.keyDown(box, { key: 'Tab' });
    expect(box.value).toBe('my own question');
  });

  it('sends on Enter', () => {
    const onSend = vi.fn();
    render(<Harness initial="hello" onSend={onSend} />);
    fireEvent.keyDown(textbox(), { key: 'Enter' });
    expect(onSend).toHaveBeenCalledWith('hello');
  });
});
