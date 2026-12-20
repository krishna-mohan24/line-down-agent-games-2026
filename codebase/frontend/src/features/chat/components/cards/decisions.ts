import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { decideProposals } from '@/lib/apiClient';
import { HttpError } from '@/lib/http';
import type {
  DecisionKind,
  DecisionRequestItem,
  DecisionResultItem,
  LinkProposal,
  LinkProposalsResult,
} from '@/lib/protocol';

const NAME_KEY = 'ma-approver-name';

/** Results that close a proposal. The others (`needs_resolution`, …) leave it open with a message. */
const CLOSING = new Set(['approved', 'rejected', 'already_decided', 'already_in_map']);

const MESSAGES: Record<string, string> = {
  needs_resolution: 'Choose the part first, or reject this link.',
  invalid_resolution: 'That choice is not one of the candidates. Choose again.',
  not_found: 'This link no longer exists. Ask for the document again.',
};

export function readApproverName(): string {
  try {
    return localStorage.getItem(NAME_KEY) ?? '';
  } catch {
    return '';
  }
}

function storeApproverName(name: string): void {
  try {
    localStorage.setItem(NAME_KEY, name);
  } catch {
    /* storage is off: the name lasts for this card only */
  }
}

export function isOpen(p: LinkProposal, results: Record<string, DecisionResultItem>): boolean {
  const open = p.status === 'proposed' || p.status === 'needs_clarification';
  const r = results[p.id];
  return open && !(r && CLOSING.has(r.result));
}

/** The part candidates a person may choose from (company candidates cannot be chosen, D7). */
export function partChoices(p: LinkProposal) {
  return (p.candidates ?? []).filter((c) => c.kind === 'part');
}

/** Ready: needs no clarification, so one batched Approve may cover it. */
export function isReady(p: LinkProposal, results: Record<string, DecisionResultItem>): boolean {
  return p.status === 'proposed' && isOpen(p, results);
}

/** Names the map does not have yet: approving makes them (as sites), so the card says so first. */
export function newToMap(p: LinkProposal): string[] {
  return [p.src_id ? null : p.src_raw, p.dst_id ? null : p.dst_raw].filter((n): n is string => Boolean(n));
}

/** The key a "lists all of X's suppliers" tick is shared by: one tick covers every link into the same company. */
export function upstreamKey(p: LinkProposal): string | null {
  return p.dst_id ? p.dst_id : null;
}

export function followUp(filename: string, approved: number, rejected: number): string {
  const links = (n: number) => `${n} link${n === 1 ? '' : 's'}`;
  const parts = [
    approved > 0 ? `approved ${links(approved)}` : null,
    rejected > 0 ? `rejected ${links(rejected)}` : null,
  ];
  return `I ${parts.filter(Boolean).join(' and ')} from ${filename}. Check the exposure again.`;
}

/**
 * State and calls for the decision controls on a `link_proposals` card. Only a click reaches `decide`; the agent
 * has no way to. After the last open link is decided, one follow-up turn asks the agent to check the exposure again.
 */
export function useProposalDecisions(data: LinkProposalsResult, onSend?: (text: string) => void) {
  const [name, setNameState] = useState(readApproverName);
  const [results, setResults] = useState<Record<string, DecisionResultItem>>({});
  const [choice, setChoice] = useState<Record<string, string>>({});
  const [complete, setComplete] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tally, setTally] = useState({ approved: 0, rejected: 0 });
  const [followed, setFollowed] = useState(false);
  const send = useRef(onSend);
  useEffect(() => {
    send.current = onSend;
  });
  const inFlight = useRef(false);

  const setName = useCallback((v: string) => {
    setNameState(v);
    storeApproverName(v.trim());
  }, []);

  const byId = useMemo(() => new Map(data.items.map((p) => [p.id, p])), [data.items]);
  const openCount = data.items.filter((p) => isOpen(p, results)).length;
  const ready = data.items.filter((p) => isReady(p, results));
  const canAct = name.trim().length > 0 && !busy;

  const sendFollowUp = useCallback(
    (a: number, r: number) => {
      if (a + r === 0 || !send.current) return false;
      send.current(followUp(data.filename, a, r));
      setFollowed(true);
      return true;
    },
    [data.filename],
  );

  const decide = useCallback(
    async (entries: { id: string; decision: DecisionKind }[]) => {
      const who = name.trim();
      if (!who || entries.length === 0 || inFlight.current) return;
      inFlight.current = true;
      setBusy(true);
      setError(null);
      const items: DecisionRequestItem[] = entries.map(({ id, decision }) => {
        const p = byId.get(id)!;
        const part = choice[id];
        const key = upstreamKey(p);
        return {
          proposal_id: id,
          decision,
          ...(decision === 'approve' && part ? { resolution: { part_id: part } } : {}),
          ...(decision === 'approve' && key && complete[key] ? { upstream_complete: true } : {}),
        };
      });
      try {
        const res = await decideProposals(who, items);
        const merged = { ...results };
        let a = tally.approved;
        let r = tally.rejected;
        for (const item of res.items) {
          merged[item.proposal_id] = item;
          if (item.result === 'approved' || item.result === 'already_in_map') a += 1;
          if (item.result === 'rejected') r += 1;
        }
        setResults(merged);
        setTally({ approved: a, rejected: r });
        const stillOpen = data.items.some((p) => isOpen(p, merged));
        if (!stillOpen && !followed) sendFollowUp(a, r);
      } catch (e) {
        setError(
          e instanceof HttpError && e.status === 422
            ? e.message
            : "Couldn't record the decision. Check your connection and try again.",
        );
      } finally {
        inFlight.current = false;
        setBusy(false);
      }
    },
    [name, byId, choice, complete, results, tally, data.items, followed, sendFollowUp],
  );

  return {
    name,
    setName,
    results,
    choice,
    pick: (id: string, partId: string) => setChoice((c) => ({ ...c, [id]: partId })),
    complete,
    tick: (key: string, on: boolean) => setComplete((c) => ({ ...c, [key]: on })),
    busy,
    error,
    canAct,
    ready,
    openCount,
    tally,
    followed,
    canCheckAgain: tally.approved + tally.rejected > 0 && !followed && Boolean(onSend),
    checkAgain: () => sendFollowUp(tally.approved, tally.rejected),
    approve: (id: string) => decide([{ id, decision: 'approve' }]),
    reject: (id: string) => decide([{ id, decision: 'reject' }]),
    approveReady: () => decide(ready.map((p) => ({ id: p.id, decision: 'approve' as const }))),
    messageFor: (id: string) => MESSAGES[results[id]?.result ?? ''] ?? null,
  };
}
