import type { Card, Notice } from '@/lib/protocol';
import { isExposureResult } from './exposure';
import { ExposureCard } from './ExposureCard';
import { NoticeDraftCard } from './NoticeDraftCard';
import { ObligationsCard } from './ObligationsCard';
import { isNoticeDraft, isObligationsResult } from './obligations';
import { LinkProposalsCard } from './LinkProposalsCard';
import { isLinkProposalsResult } from './proposals';
import { isRunwayResult } from './runway';
import { RunwayCard } from './RunwayCard';

/** Picks the renderer for a card by `kind`. Unknown kinds, and data that doesn't fit its kind, render nothing. */
export function CardRenderer({ card, onSend }: { card: Card; onSend?: (text: string) => void }) {
  switch (card.kind) {
    case 'exposure':
      return isExposureResult(card.data) ? <ExposureCard data={card.data} /> : null;
    case 'runway':
      return isRunwayResult(card.data) ? <RunwayCard data={card.data} /> : null;
    case 'link_proposals':
      return isLinkProposalsResult(card.data) ? <LinkProposalsCard data={card.data} onSend={onSend} /> : null;
    case 'obligations':
      return isObligationsResult(card.data) ? <ObligationsCard data={card.data} /> : null;
    case 'notice_draft':
      return isNoticeDraft(card.data) ? <NoticeDraftCard data={card.data as Notice} /> : null;
    default:
      return null;
  }
}
