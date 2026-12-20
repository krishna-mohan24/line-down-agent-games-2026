import { motion } from 'motion/react';
import { useId } from 'react';
import { Icon } from '@/components/ui/Icon';
import type { LinkProposal, LinkProposalsResult, ProposalPage } from '@/lib/protocol';
import { PageEvidence, type PageBox } from './PageEvidence';
import { ProposalStatusBadge } from './ProposalStatusBadge';
import { boxStyle, droppedLines, modelLabel, routeLabel, unreadableLine } from './proposals';
import { isOpen, newToMap, partChoices, upstreamKey, useProposalDecisions } from './decisions';

interface Numbered {
  n: number;
  p: LinkProposal;
}

/**
 * The `link_proposals` card: links proposed from an uploaded document, grouped by page, each with its status and
 * evidence (the page image with the region outlined, or the quote: cut #1), plus the route and model each page went
 * to (BR10) and what was left out. A person decides each link here (BL-005): Approve, Reject, or choose a candidate
 * part for an unclear one. Nothing becomes a link until that click, and the agent cannot make it (ADR 007).
 */
export function LinkProposalsCard({
  data,
  onSend,
}: {
  data: LinkProposalsResult;
  onSend?: (text: string) => void;
}) {
  const titleId = useId();
  const nameId = useId();
  const d = useProposalDecisions(data, onSend);
  const items: Numbered[] = data.items.map((p, i) => ({ n: i + 1, p }));
  const pageInfo = new Map<number, ProposalPage>((data.pages ?? []).map((pg) => [pg.n, pg]));
  const pageNumbers = [...new Set([...pageInfo.keys(), ...data.items.map((p) => p.page_no)])].sort(
    (a, b) => a - b,
  );
  const notes = [unreadableLine(data.unreadable_pages), ...droppedLines(data.dropped)].filter(
    (l): l is string => Boolean(l),
  );
  const proposed = data.items.filter((p) => p.status === 'proposed' && isOpen(p, d.results)).length;
  const unclear = data.items.filter((p) => p.status === 'needs_clarification' && isOpen(p, d.results)).length;
  const hasOpen = d.openCount > 0;
  const firstOfCompany = new Set<string>();

  return (
    <motion.section
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, ease: [0.2, 0, 0, 1] }}
      aria-labelledby={titleId}
      data-testid="link-proposals-card"
      className="mb-3 rounded-card border border-l-4 border-outline-variant border-l-primary bg-surface-container-low px-4 py-3"
    >
      <header>
        <h3 id={titleId} className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
          Links from a document
        </h3>
        <p className="mt-0.5 flex items-center gap-1.5 text-sm font-medium text-heading">
          <Icon name="description" size={16} className="text-muted-icon" />
          <span className="truncate">{data.filename}</span>
        </p>
        <p
          className="mt-2 flex items-start gap-1.5 rounded-control border border-outline-variant bg-surface px-2.5 py-1.5 text-sm text-on-surface"
          data-testid="proposals-guard"
        >
          <Icon name="lock" size={16} className="mt-1 text-primary" />
          <span>
            <span className="font-semibold">Proposed links:</span> not used in any answer until approved
          </span>
        </p>
        {data.items.length > 0 && (
          <p className="mt-1.5 text-xs text-on-surface-variant" data-testid="proposals-summary">
            {proposed} proposed
            {unclear > 0 ? ` · ${unclear} need${unclear === 1 ? 's' : ''} clarification` : ''}
            {d.tally.approved + d.tally.rejected > 0
              ? ` · ${d.tally.approved} approved · ${d.tally.rejected} rejected`
              : ''}
          </p>
        )}
      </header>

      {hasOpen && (
        <div className="mt-3 flex flex-wrap items-end gap-x-4 gap-y-2" data-testid="decision-bar">
          <div>
            <label htmlFor={nameId} className="block text-xs font-semibold text-on-surface-variant">
              Your name
            </label>
            <input
              id={nameId}
              value={d.name}
              onChange={(e) => d.setName(e.target.value)}
              maxLength={80}
              autoComplete="name"
              placeholder="Who is deciding?"
              className="mt-0.5 w-48 rounded-control border border-outline bg-surface px-2 py-1 text-sm text-on-surface"
            />
            <p className="mt-0.5 text-xs text-on-surface-variant">
              Recorded with each decision. Not a sign-in.
            </p>
          </div>
          {d.ready.length > 0 && (
            <button
              type="button"
              onClick={() => void d.approveReady()}
              disabled={!d.canAct}
              className="inline-flex items-center gap-1.5 rounded-control bg-primary px-3 py-1.5 text-sm font-semibold text-on-primary hover:opacity-90 disabled:opacity-60"
            >
              <Icon name="check" size={16} />
              Approve all ready ({d.ready.length})
            </button>
          )}
        </div>
      )}
      {hasOpen && !d.name.trim() && (
        <p className="mt-1 text-xs text-on-surface-variant">Enter your name to approve or reject.</p>
      )}
      {d.error && (
        <p role="alert" className="mt-2 text-sm text-on-error-container" data-testid="decision-error">
          {d.error}
        </p>
      )}
      {d.canCheckAgain && (
        <button
          type="button"
          onClick={() => d.checkAgain()}
          className="mt-2 inline-flex items-center gap-1.5 rounded-control border border-outline px-3 py-1.5 text-sm font-semibold text-on-surface hover:bg-surface"
        >
          <Icon name="refresh" size={16} />
          Check the exposure again
        </button>
      )}

      {notes.length > 0 && (
        <ul className="mt-2 space-y-0.5" data-testid="proposals-notes">
          {notes.map((line) => (
            <li key={line} className="flex items-start gap-1.5 text-sm text-on-surface-variant">
              <Icon name="info" size={16} className="mt-1 text-primary" />
              {line}
            </li>
          ))}
        </ul>
      )}

      {data.items.length === 0 && (
        <p className="mt-2 text-sm text-on-surface-variant">No links were proposed from this document.</p>
      )}

      {pageNumbers.map((n) => {
        const info = pageInfo.get(n);
        const onPage = items.filter((x) => x.p.page_no === n);
        const boxes: PageBox[] = onPage
          .filter((x) => boxStyle(x.p.evidence_box) !== null)
          .map((x) => ({
            n: x.n,
            box: x.p.evidence_box as [number, number, number, number],
            label: `${x.n}: ${x.p.src_raw} → ${x.p.dst_raw}`,
          }));
        if (!info && onPage.length === 0) return null;
        return (
          <section key={n} className="mt-3 border-t border-outline-variant pt-3" aria-label={`Page ${n}`}>
            <div className="flex flex-wrap items-center gap-2">
              <h4 className="text-sm font-semibold text-on-surface">Page {n}</h4>
              {info && (
                <span
                  className="inline-flex items-center gap-1 rounded-chip border border-outline-variant bg-surface px-1.5 py-0.5 text-xs text-on-surface-variant"
                  data-testid="page-route"
                >
                  {routeLabel(info.route)} · {modelLabel(info.model)}
                  {info.escalated ? ' (escalated)' : ''}
                </span>
              )}
            </div>
            {info?.reason && (
              <details className="mt-1 text-xs text-on-surface-variant">
                <summary className="cursor-pointer rounded-control px-0.5 hover:text-on-surface">
                  Why this model
                </summary>
                <p className="mt-1">{info.reason}</p>
                <p className="mt-0.5">
                  Model <code className="font-mono">{info.model}</code>
                  {typeof info.latency_ms === 'number' ? ` · ${(info.latency_ms / 1000).toFixed(1)} s` : ''}
                  {typeof info.est_cost_usd === 'number' ? ` · est. $${info.est_cost_usd.toFixed(4)}` : ''}
                </p>
              </details>
            )}

            {boxes.length > 0 && (
              <div className="mt-2">
                <PageEvidence documentId={data.document_id} page={n} filename={data.filename} boxes={boxes} />
              </div>
            )}

            {onPage.length > 0 && (
              <ol className="mt-2 space-y-2" aria-label={`Proposed links on page ${n}`}>
                {onPage.map(({ n: num, p }) => {
                  const boxed = boxStyle(p.evidence_box) !== null;
                  const result = d.results[p.id];
                  const open = isOpen(p, d.results);
                  const effective = open
                    ? p.status
                    : result?.result === 'rejected'
                      ? 'rejected'
                      : result?.result === 'already_decided' && result.status
                        ? result.status
                        : result
                          ? 'approved'
                          : p.status;
                  const choices = partChoices(p);
                  const fresh = newToMap(p);
                  const key = upstreamKey(p);
                  const showTick = open && key !== null && !firstOfCompany.has(key);
                  if (showTick && key) firstOfCompany.add(key);
                  const detail = [p.material, p.part_raw ? `part ${p.part_raw}` : null]
                    .filter(Boolean)
                    .join(' · ');
                  return (
                    <li
                      key={p.id}
                      data-testid="proposal"
                      className="rounded-control border border-outline-variant bg-surface px-3 py-2"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <p className="flex min-w-0 items-start gap-2 text-sm">
                          <span
                            className="mt-0.5 inline-flex h-5 min-w-5 shrink-0 items-center justify-center rounded-[3px] bg-primary px-1 text-[11px] font-semibold text-on-primary"
                            aria-label={`Link ${num}`}
                          >
                            {num}
                          </span>
                          <span className="min-w-0">
                            <span className="font-medium text-on-surface">{p.src_raw}</span>
                            <span className="text-on-surface-variant"> → </span>
                            <span className="font-medium text-on-surface">{p.dst_raw}</span>
                            {detail && (
                              <span className="block text-xs text-on-surface-variant">{detail}</span>
                            )}
                          </span>
                        </p>
                        <ProposalStatusBadge status={effective} />
                      </div>

                      {fresh.length > 0 && open && (
                        <p className="mt-1.5 text-xs text-on-surface" data-testid="new-to-map">
                          <span className="font-semibold">New to the map:</span> {fresh.join(', ')}. Approving
                          adds {fresh.length === 1 ? 'it' : 'them'} as a site.
                        </p>
                      )}

                      {open && p.status === 'needs_clarification' && choices.length > 0 && (
                        <div className="mt-1.5" data-testid="candidates">
                          <p className="text-xs text-on-surface-variant" id={`${p.id}-q`}>
                            Which part is meant?
                          </p>
                          <div
                            role="radiogroup"
                            aria-labelledby={`${p.id}-q`}
                            className="mt-1 flex flex-wrap gap-1.5"
                          >
                            {choices.map((c) => {
                              const on = d.choice[p.id] === c.id;
                              return (
                                <button
                                  key={c.id}
                                  type="button"
                                  role="radio"
                                  aria-checked={on}
                                  onClick={() => d.pick(p.id, c.id)}
                                  className={
                                    on
                                      ? 'rounded-chip border border-primary bg-primary-container px-2 py-0.5 text-xs font-semibold text-on-primary-container'
                                      : 'rounded-chip border border-outline bg-surface px-2 py-0.5 text-xs text-on-surface hover:bg-surface-container'
                                  }
                                >
                                  {c.name}
                                </button>
                              );
                            })}
                          </div>
                        </div>
                      )}
                      {p.status === 'needs_clarification' &&
                        choices.length === 0 &&
                        (p.candidates?.length ?? 0) > 0 && (
                          <p className="mt-1.5 text-xs text-on-surface" data-testid="candidates">
                            <span className="text-on-surface-variant">Which one is meant? Candidates: </span>
                            {p.candidates!.map((c) => c.name).join(', ')}
                          </p>
                        )}
                      {open && p.status === 'needs_clarification' && choices.length === 0 && (
                        <p className="mt-1 text-xs text-on-surface-variant" data-testid="no-choices">
                          Only a part can be chosen here. Reject this link, or attach a clearer document.
                        </p>
                      )}
                      {open && p.status === 'needs_clarification' && choices.length > 0 && (
                        <p className="mt-1 text-xs text-on-surface-variant">
                          The part is recorded with the approval. It does not change which suppliers are
                          exposed.
                        </p>
                      )}

                      {boxed && (
                        <p className="mt-1.5 text-xs text-on-surface-variant">
                          Evidence outlined as {num} on the page {n} image
                        </p>
                      )}
                      {p.evidence_quote && (
                        <blockquote className="mt-1.5 border-l-2 border-primary pl-2 text-sm italic text-on-surface">
                          “{p.evidence_quote}”
                          <span className="ml-1 not-italic text-xs text-on-surface-variant">
                            (page {p.page_no})
                          </span>
                        </blockquote>
                      )}
                      {!boxed && !p.evidence_quote && (
                        <p className="mt-1.5 text-xs text-on-error-container">
                          No evidence was returned for this link.
                        </p>
                      )}

                      {open && (
                        <div className="mt-2 space-y-1.5" data-testid="decision-controls">
                          {showTick && key && (
                            <label className="flex items-start gap-1.5 text-xs text-on-surface">
                              <input
                                type="checkbox"
                                checked={Boolean(d.complete[key])}
                                onChange={(e) => d.tick(key, e.target.checked)}
                                className="mt-0.5"
                              />
                              <span>This document lists all of {p.dst_raw}&apos;s suppliers</span>
                            </label>
                          )}
                          <div className="flex flex-wrap items-center gap-2">
                            <button
                              type="button"
                              onClick={() => void d.approve(p.id)}
                              disabled={!d.canAct || (p.status === 'needs_clarification' && !d.choice[p.id])}
                              aria-label={`Approve link ${num}`}
                              className="inline-flex items-center gap-1.5 rounded-control bg-primary px-3 py-1 text-sm font-semibold text-on-primary hover:opacity-90 disabled:opacity-60"
                            >
                              <Icon name="check" size={16} />
                              Approve
                            </button>
                            <button
                              type="button"
                              onClick={() => void d.reject(p.id)}
                              disabled={!d.canAct}
                              aria-label={`Reject link ${num}`}
                              className="inline-flex items-center gap-1.5 rounded-control border border-outline px-3 py-1 text-sm font-semibold text-on-surface hover:bg-surface-container disabled:opacity-60"
                            >
                              <Icon name="close" size={16} />
                              Reject
                            </button>
                          </div>
                          {d.messageFor(p.id) && (
                            <p
                              role="alert"
                              className="text-xs text-on-error-container"
                              data-testid="decision-note"
                            >
                              {d.messageFor(p.id)}
                            </p>
                          )}
                        </div>
                      )}
                      {!open && result && (
                        <p className="mt-2 text-xs text-on-surface" data-testid="decision-result">
                          {result.result === 'approved' && 'Approved: now used in answers.'}
                          {result.result === 'already_in_map' && 'Already in the map: recorded as approved.'}
                          {result.result === 'rejected' && 'Rejected: not used in any answer.'}
                          {result.result === 'already_decided' && 'Already decided earlier.'}
                          {(result.created_nodes?.length ?? 0) > 0 &&
                            ` Added to the map as a site: ${result.created_nodes!.join(', ')}.`}
                        </p>
                      )}
                    </li>
                  );
                })}
              </ol>
            )}
          </section>
        );
      })}
    </motion.section>
  );
}
