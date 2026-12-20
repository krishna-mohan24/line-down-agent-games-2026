import { useState } from 'react';
import { Icon } from '@/components/ui/Icon';
import { documentPageUrl } from '@/lib/apiClient';
import { boxStyle } from './proposals';

export interface PageBox {
  /** Number shown on the box and next to its proposal. */
  n: number;
  box: [number, number, number, number];
  label: string;
}

/** A page image with each proposal's evidence region outlined and numbered. */
export function PageEvidence({
  documentId,
  page,
  filename,
  boxes,
}: {
  documentId: string;
  page: number;
  filename: string;
  boxes: PageBox[];
}) {
  const [failed, setFailed] = useState(false);
  if (failed) {
    return (
      <p className="flex items-center gap-1.5 text-xs text-on-surface-variant">
        <Icon name="info" size={14} className="text-primary" />
        The image of page {page} isn't available; the quotes below are the evidence.
      </p>
    );
  }
  return (
    <figure className="relative w-full max-w-md overflow-hidden rounded-control border border-outline-variant bg-surface">
      <img
        src={documentPageUrl(documentId, page)}
        alt={`Page ${page} of ${filename}, with ${boxes.length} evidence ${boxes.length === 1 ? 'region' : 'regions'} outlined`}
        loading="lazy"
        onError={() => setFailed(true)}
        className="block h-auto w-full"
      />
      {boxes.map((b) => {
        const style = boxStyle(b.box);
        if (!style) return null;
        return (
          <span
            key={b.n}
            data-testid="evidence-box"
            title={b.label}
            aria-hidden="true"
            style={style}
            className="pointer-events-none absolute rounded-[2px] border-2 border-primary bg-primary/10"
          >
            <span className="absolute left-0 top-0 rounded-br-[3px] bg-primary px-1 text-[11px] font-semibold leading-4 text-on-primary">
              {b.n}
            </span>
          </span>
        );
      })}
    </figure>
  );
}
