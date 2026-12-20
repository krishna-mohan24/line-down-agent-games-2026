import { describe, expect, it } from 'vitest';
import { linkifyCitations } from '@/features/chat/components/AnswerMarkdown';

describe('linkifyCitations', () => {
  it('links single, adjacent and grouped citations', () => {
    expect(linkifyCitations('A [1]. B [2][3]. C [1, 4].')).toBe(
      'A [1](#cite-1). B [2](#cite-2)[3](#cite-3). C [1](#cite-1)[4](#cite-4).',
    );
  });

  it('links a citation before a colon', () => {
    expect(linkifyCitations('Two cues [1]:')).toBe('Two cues [1](#cite-1):');
  });

  it('leaves markdown links, reference definitions and fenced code alone', () => {
    const md = 'See [1](https://x).\n\n[2]: https://example.com\n```\nlist[1, 2]\n```';
    expect(linkifyCitations(md)).toBe(md);
  });
});
