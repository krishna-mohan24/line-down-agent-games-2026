import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { toChatEvent } from '@/lib/agentsClient';
import type { Card, ExposureResult } from '@/lib/protocol';
import { createSseParser, type SseFrame } from '@/lib/sse';
import { CardRenderer } from '@/features/chat/components/cards/CardRenderer';
import { createAssistantMessage, reduceAssistant } from '@/features/chat/reducer';
import { useChatStore } from '@/features/chat/store';
import type { AssistantMessage, ChatEvent } from '@/features/chat/types';

// Fixtures follow the POST /api/graph/exposure example in codebase/docs/api-contracts.md (the exposure card's data).
const cannotRuleOut: ExposureResult = {
  site: { query: 'NorthRiver', id: null, name: null },
  vehicle: { id: 'v-t1', name: 'T1 pickup' },
  verdict: 'cannot_rule_out',
  paths: [],
  unknowns: [
    { id: 'c-bri', name: 'Brightline Stamping', reason: 'no upstream records' },
    { id: 'c-cor', name: 'Corvan Castings', reason: 'no upstream records' },
  ],
  checked_vehicles: [{ id: 'v-t1', name: 'T1 pickup', verdict: 'cannot_rule_out' }],
};

const exposed: ExposureResult = {
  site: { query: 'NorthRiver', id: 's-nr', name: 'NorthRiver Aluminum' },
  vehicle: { id: 'v-t1', name: 'T1 pickup' },
  verdict: 'exposed',
  paths: [
    {
      nodes: [
        { id: 's-nr', kind: 'site', name: 'NorthRiver Aluminum' },
        { id: 'c-bri', kind: 'company', name: 'Brightline Stamping' },
        { id: 'p-hood', kind: 'part', name: 'Aluminum hood' },
        { id: 'v-t1', kind: 'vehicle', name: 'T1 pickup' },
      ],
      links: [
        {
          from: 's-nr',
          to: 'c-bri',
          kind: 'supplies',
          material: 'aluminum sheet',
          source: 'document',
          source_ref: null,
          proposal_id: 'prop-1',
        },
        {
          from: 'c-bri',
          to: 'p-hood',
          kind: 'makes',
          material: null,
          source: 'erp',
          source_ref: 'ERP sourcing record SR-1042',
          proposal_id: null,
        },
        {
          from: 'p-hood',
          to: 'v-t1',
          kind: 'used_in',
          material: null,
          source: 'erp',
          source_ref: 'ERP bill of materials BOM-T1-07',
          proposal_id: null,
        },
      ],
    },
  ],
  unknowns: [{ id: 'c-cor', name: 'Corvan Castings', reason: 'no upstream records' }],
  checked_vehicles: [{ id: 'v-t1', name: 'T1 pickup', verdict: 'exposed' }],
};

const notExposed: ExposureResult = {
  site: { query: 'NorthRiver', id: null, name: null },
  vehicle: { id: 'v-c3', name: 'C3 crossover' },
  verdict: 'not_exposed',
  paths: [],
  unknowns: [],
  checked_vehicles: [{ id: 'v-c3', name: 'C3 crossover', verdict: 'not_exposed' }],
};

const card = (data: ExposureResult, id = 'call-abc'): Card => ({ id, kind: 'exposure', data });

describe('card event', () => {
  it('parses an SSE card frame into a typed card event', () => {
    const frames: SseFrame[] = [];
    const parser = createSseParser((f) => frames.push(f));
    const payload = JSON.stringify(card(cannotRuleOut));
    parser.push(`event: card\ndata: ${payload.slice(0, 40)}`);
    parser.push(`${payload.slice(40)}\n\n`);
    parser.flush();
    expect(frames).toHaveLength(1);
    expect(toChatEvent(frames[0].event, frames[0].data)).toEqual({ type: 'card', data: card(cannotRuleOut) });
  });

  it('stores cards on the assistant message, upserting by id and kind', () => {
    const events: ChatEvent[] = [
      { type: 'card', data: card(cannotRuleOut, 'call-1') },
      { type: 'card', data: { id: 'call-2', kind: 'runway', data: {} } },
      { type: 'card', data: card(exposed, 'call-1') },
      { type: 'text', data: { delta: 'Answer' } },
    ];
    const msg = events.reduce(reduceAssistant, createAssistantMessage('a-1', 'q'));
    expect(msg.cards.map((c) => [c.id, c.kind])).toEqual([
      ['call-1', 'exposure'],
      ['call-2', 'runway'],
    ]);
    expect((msg.cards[0].data as ExposureResult).verdict).toBe('exposed');
  });

  it('keeps cards when a stored session is loaded', () => {
    useChatStore.getState().loadSession({
      id: 's-1',
      agent_id: 'blast_radius',
      title: 't',
      messages: [
        { id: 'u-1', role: 'user', text: 'Does the NorthRiver fire affect our pickup?', created_at: '' },
        { id: 'm-1', role: 'assistant', text: 'x', cards: [card(cannotRuleOut)], created_at: '' },
      ],
    });
    const assistant = useChatStore.getState().messages[1] as AssistantMessage;
    expect(assistant.cards).toEqual([card(cannotRuleOut)]);
  });
});

describe('ExposureCard', () => {
  it('shows "Can\'t rule it out" and names the suppliers without upstream records', () => {
    render(<CardRenderer card={card(cannotRuleOut)} />);
    const section = screen.getByRole('region', { name: 'Exposure check' });
    expect(within(section).getByText("Can't rule it out")).toBeTruthy();
    const unknowns = within(screen.getByTestId('unknowns'));
    expect(unknowns.getByText('Brightline Stamping')).toBeTruthy();
    expect(unknowns.getByText('Corvan Castings')).toBeTruthy();
    expect(section.textContent).toContain('T1 pickup');
  });

  it('shows "Exposed" with each link of the path and its evidence', () => {
    render(<CardRenderer card={card(exposed)} />);
    expect(screen.getByText('Exposed')).toBeTruthy();
    for (const name of ['NorthRiver Aluminum', 'Brightline Stamping', 'Aluminum hood']) {
      expect(screen.getAllByText(name).length).toBeGreaterThan(0);
    }
    const evidence = screen.getAllByTestId('evidence').map((e) => e.textContent);
    expect(evidence).toEqual([
      'From document',
      'ERP sourcing record SR-1042',
      'ERP bill of materials BOM-T1-07',
    ]);
  });

  it('shows "Not exposed" with no paths or unknowns', () => {
    render(<CardRenderer card={card(notExposed)} />);
    expect(screen.getByText('Not exposed')).toBeTruthy();
    expect(screen.queryByTestId('unknowns')).toBeNull();
    expect(screen.queryByTestId('evidence')).toBeNull();
  });

  it('shows the card verdict verbatim, whatever the answer text says (F6)', () => {
    render(<CardRenderer card={{ ...card(cannotRuleOut) }} />);
    expect(screen.queryByText('Not exposed')).toBeNull();
    expect(
      screen.getByText("Can't rule it out").closest('[data-verdict]')?.getAttribute('data-verdict'),
    ).toBe('cannot_rule_out');
  });

  it('ignores unknown kinds and exposure data without a valid verdict', () => {
    const { container } = render(
      <>
        <CardRenderer card={{ id: 'x', kind: 'mystery', data: { verdict: 'exposed' } }} />
        <CardRenderer card={{ id: 'y', kind: 'exposure', data: { verdict: 'maybe' } }} />
      </>,
    );
    expect(container.innerHTML).toBe('');
  });
});
