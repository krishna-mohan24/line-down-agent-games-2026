import type { LinkProposal, LinkProposalsResult } from '@/lib/protocol';

/** A `link_proposals` card is shown only when its data has the tool result's shape. */
export function isLinkProposalsResult(data: unknown): data is LinkProposalsResult {
  if (typeof data !== 'object' || data === null) return false;
  const d = data as { document_id?: unknown; items?: unknown; pages?: unknown };
  return typeof d.document_id === 'string' && Array.isArray(d.items);
}

const ROUTES: Record<string, string> = {
  typed: 'Typed',
  handwritten: 'Handwritten',
  low_quality: 'Low quality',
  blank: 'Blank',
};

export function routeLabel(route: string): string {
  return ROUTES[route] ?? route.replace(/_/g, ' ');
}

/** "gemini-3.5-flash-lite" → "Flash-Lite", "…-pro…" → "Pro", "…-flash" → "Flash"; else the model id. */
export function modelLabel(model: string | null | undefined): string {
  const m = (model ?? '').toLowerCase();
  if (!m) return 'No model';
  if (m.includes('flash-lite')) return 'Flash-Lite';
  if (m.includes('pro')) return 'Pro';
  if (m.includes('flash')) return 'Flash';
  return model ?? '';
}

/** [ymin, xmin, ymax, xmax] in 0–1000 → CSS percentages; null when the box is missing or malformed. */
export function boxStyle(
  box: LinkProposal['evidence_box'],
): { top: string; left: string; width: string; height: string } | null {
  if (
    !Array.isArray(box) ||
    box.length !== 4 ||
    box.some((v) => typeof v !== 'number' || !Number.isFinite(v))
  ) {
    return null;
  }
  const clamp = (v: number) => Math.min(1000, Math.max(0, v));
  const [ymin, xmin, ymax, xmax] = box.map(clamp);
  if (ymax <= ymin || xmax <= xmin) return null;
  const pct = (v: number) => `${v / 10}%`;
  return { top: pct(ymin), left: pct(xmin), width: pct(xmax - xmin), height: pct(ymax - ymin) };
}

function plural(n: number, one: string, many: string): string {
  return n === 1 ? one : many;
}

/** Lines saying what was left out: invented companies and items that failed validation. */
export function droppedLines(dropped: LinkProposalsResult['dropped']): string[] {
  const lines: string[] = [];
  const invented = dropped?.invented_company ?? 0;
  const invalid = dropped?.invalid ?? 0;
  if (invented > 0) {
    lines.push(
      `${invented} ${plural(invented, 'company', 'companies')} not found in the text ${plural(invented, 'was', 'were')} left out`,
    );
  }
  if (invalid > 0) {
    lines.push(
      `${invalid} ${plural(invalid, 'item', 'items')} that failed validation ${plural(invalid, 'was', 'were')} left out`,
    );
  }
  return lines;
}

/** [2] → "Page 2 couldn't be read"; [2, 3] → "Pages 2 and 3 couldn't be read". */
export function unreadableLine(pages: number[] | null | undefined): string | null {
  if (!pages || pages.length === 0) return null;
  if (pages.length === 1) return `Page ${pages[0]} couldn't be read`;
  const list = `${pages.slice(0, -1).join(', ')} and ${pages[pages.length - 1]}`;
  return `Pages ${list} couldn't be read`;
}
