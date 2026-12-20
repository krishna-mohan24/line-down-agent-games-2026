import type { ExposureLink, ExposureResult, ExposureVerdict, GraphNode } from '@/lib/protocol';

export interface VerdictMeta {
  label: string;
  /** Fixed rule text (product BR1): what the verdict means, never model text. */
  meaning: string;
  icon: string;
}

export const VERDICTS: Record<ExposureVerdict, VerdictMeta> = {
  exposed: {
    label: 'Exposed',
    meaning: 'At least one confirmed supplier path reaches the vehicle.',
    icon: 'error',
  },
  cannot_rule_out: {
    label: "Can't rule it out",
    meaning: 'No confirmed path, but some suppliers in the supply tree have no upstream records.',
    icon: 'warning',
  },
  not_exposed: {
    label: 'Not exposed',
    meaning: 'Every relevant supplier is mapped and no path reaches the vehicle.',
    icon: 'check_circle',
  },
};

export function isVerdict(value: unknown): value is ExposureVerdict {
  return typeof value === 'string' && Object.hasOwn(VERDICTS, value);
}

/** The card's data is shown only when it carries one of the three verdicts; anything else is not an exposure result. */
export function isExposureResult(data: unknown): data is ExposureResult {
  return typeof data === 'object' && data !== null && isVerdict((data as { verdict?: unknown }).verdict);
}

const NODE_KIND: Record<string, { label: string; icon: string }> = {
  site: { label: 'Site', icon: 'factory' },
  company: { label: 'Supplier', icon: 'business' },
  supplier: { label: 'Supplier', icon: 'business' },
  part: { label: 'Part', icon: 'inventory' },
  vehicle: { label: 'Vehicle', icon: 'local_shipping' },
};

export function nodeKind(kind: string): { label: string; icon: string } {
  return NODE_KIND[kind] ?? { label: kind, icon: 'place' };
}

/** The link joining `a` → `b`: matched by ids, else by position (links[i] joins nodes[i] and nodes[i + 1]). */
export function linkBetween(
  links: ExposureLink[],
  a: GraphNode,
  b: GraphNode,
  index: number,
): ExposureLink | undefined {
  return links.find((l) => l.from === a.id && l.to === b.id) ?? links[index];
}

/** Evidence for one link: "from document" for a link confirmed from a document proposal, else its source_ref. */
export function evidenceText(link: ExposureLink | undefined): string {
  if (!link) return 'No evidence recorded';
  if (link.proposal_id) return link.source_ref ? `From document · ${link.source_ref}` : 'From document';
  return link.source_ref || 'No evidence recorded';
}
