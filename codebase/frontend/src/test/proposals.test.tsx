import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { LinkProposalsResult } from '@/lib/protocol';
import { CardRenderer } from '@/features/chat/components/cards/CardRenderer';

// Fixture follows the `link_proposals` card and POST /api/documents/{id}/proposals in codebase/docs/api-contracts.md.
const data: LinkProposalsResult = {
  document_id: 'doc-1',
  filename: 'brightline-subtier.pdf',
  pages: [
    {
      n: 1,
      route: 'handwritten',
      model: 'gemini-3-pro-preview',
      reason: 'Handwritten table: sent to the strong model',
      latency_ms: 4200,
      est_cost_usd: 0.0123,
      escalated: false,
    },
    { n: 2, route: 'blank', model: 'gemini-3.5-flash-lite', reason: 'No text found', escalated: false },
  ],
  items: [
    {
      id: 'p-1',
      page_no: 1,
      kind: 'supplies',
      src_raw: 'NorthRiver Aluminum (Plant 2)',
      dst_raw: 'Brightline Stamping',
      part_raw: 'AL-HOOD-T1',
      material: 'aluminum sheet 5182-O',
      src_id: null,
      dst_id: 'c-bri',
      part_id: 'p-hood',
      status: 'proposed',
      candidates: [],
      evidence_quote: 'NorthRiver Aluminum, Plant 2 — aluminum sheet 5182-O — AL-HOOD-T1',
      evidence_box: [120, 80, 180, 920],
      confidence: 0.92,
      extracted_by_model: 'gemini-3-pro-preview',
    },
    {
      id: 'p-2',
      page_no: 1,
      kind: 'supplies',
      src_raw: 'NorthRiver Aluminum',
      dst_raw: 'Corvan',
      part_raw: 'AL-XM',
      material: 'aluminum ingot',
      src_id: null,
      dst_id: null,
      part_id: null,
      status: 'needs_clarification',
      candidates: [
        { id: 'c-cor', name: 'Corvan Castings', kind: 'company' },
        { id: 'c-cov', name: 'Corvan Metals', kind: 'company' },
      ],
      evidence_quote: 'NorthRiver → Corvan, AL-XM, ingot',
      evidence_box: null,
      confidence: 0.61,
      extracted_by_model: 'gemini-3-pro-preview',
    },
  ],
  unreadable_pages: [2],
  dropped: { invented_company: 1, invalid: 0 },
};

describe('LinkProposalsCard', () => {
  it('says proposed links are not used until approved, and shows each page route and model', () => {
    render(<CardRenderer card={{ id: 'call-d', kind: 'link_proposals', data }} />);
    const card = screen.getByRole('region', { name: 'Links from a document' });
    expect(within(card).getByText('brightline-subtier.pdf')).toBeTruthy();
    expect(screen.getByTestId('proposals-guard').textContent).toBe(
      'Proposed links: not used in any answer until approved',
    );
    expect(screen.getAllByTestId('page-route').map((e) => e.textContent)).toEqual([
      'Handwritten · Pro',
      'Blank · Flash-Lite',
    ]);
    expect(screen.getAllByText('Why this model')[0].closest('details')?.textContent).toContain(
      'Handwritten table: sent to the strong model',
    );
    const notes = screen.getByTestId('proposals-notes').textContent;
    expect(notes).toContain("Page 2 couldn't be read");
    expect(notes).toContain('1 company not found in the text was left out');
    // Decisions need a name first: the buttons are there, and off until one is typed (BL-005).
    const buttons = screen.getAllByRole('button', { name: /^(approve|reject) link/i });
    expect(buttons).toHaveLength(4);
    expect(buttons.every((b) => (b as HTMLButtonElement).disabled)).toBe(true);
  });

  it('draws the evidence box on the page image for a proposal with a box', () => {
    render(<CardRenderer card={{ id: 'call-d', kind: 'link_proposals', data }} />);
    const img = screen.getByRole('img', { name: /Page 1 of brightline-subtier.pdf/ }) as HTMLImageElement;
    expect(img.getAttribute('src')).toBe('/api/documents/doc-1/pages/1');
    const boxes = screen.getAllByTestId('evidence-box');
    expect(boxes).toHaveLength(1);
    expect(boxes[0].style.top).toBe('12%');
    expect(boxes[0].style.left).toBe('8%');
    expect(boxes[0].style.width).toBe('84%');
    expect(boxes[0].style.height).toBe('6%');
    const first = screen.getAllByTestId('proposal')[0];
    expect(first.textContent).toContain('NorthRiver Aluminum (Plant 2)');
    expect(first.textContent).toContain('Brightline Stamping');
    expect(first.textContent).toContain('aluminum sheet 5182-O · part AL-HOOD-T1');
    expect(within(first).getByText('Proposed')).toBeTruthy();
  });

  it('shows the quote for a proposal without a box, and the candidates when it needs clarification', () => {
    render(<CardRenderer card={{ id: 'call-d', kind: 'link_proposals', data }} />);
    const second = screen.getAllByTestId('proposal')[1];
    expect(second.querySelector('blockquote')?.textContent).toContain('NorthRiver → Corvan, AL-XM, ingot');
    expect(second.textContent).not.toContain('outlined');
    expect(within(second).getByText('Needs clarification')).toBeTruthy();
    expect(within(second).getByTestId('candidates').textContent).toContain('Corvan Castings, Corvan Metals');
  });

  it('ignores link_proposals data without a document id and items', () => {
    const { container } = render(
      <CardRenderer card={{ id: 'x', kind: 'link_proposals', data: { items: 3 } }} />,
    );
    expect(container.innerHTML).toBe('');
  });
});
