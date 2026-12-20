import { Fragment } from 'react';
import { Icon } from '@/components/ui/Icon';
import type { ExposurePath } from '@/lib/protocol';
import { evidenceText, linkBetween, nodeKind } from './exposure';

/** One confirmed path, site → supplier → part → vehicle, with the evidence for every link shown under it. */
export function ExposurePathChain({ path, index }: { path: ExposurePath; index: number }) {
  const nodes = path.nodes ?? [];
  const links = path.links ?? [];
  const summary = nodes.map((n) => n.name).join(' → ');

  return (
    <li className="rounded-control border border-outline-variant bg-surface px-3 py-2.5">
      <p className="text-xs font-medium uppercase tracking-wide text-on-surface-variant">
        Path {index + 1}
        <span className="sr-only">: {summary}</span>
      </p>
      <ol className="mt-1.5" aria-label={`Path ${index + 1} links`}>
        {nodes.map((node, i) => {
          const kind = nodeKind(node.kind);
          const next = nodes[i + 1];
          const link = next ? linkBetween(links, node, next, i) : undefined;
          const evidence = evidenceText(link);
          return (
            <Fragment key={`${node.id}-${i}`}>
              <li className="flex items-center gap-2">
                <span
                  className="flex h-6 w-6 shrink-0 items-center justify-center rounded-chip border border-outline-variant bg-surface-container-low"
                  aria-hidden="true"
                >
                  <Icon name={kind.icon} size={14} className="text-primary" />
                </span>
                <span className="min-w-0 text-sm">
                  <span className="text-on-surface-variant">{kind.label}: </span>
                  <span className="font-medium text-on-surface">{node.name}</span>
                </span>
              </li>
              {next && (
                <li
                  className="ml-3 flex gap-2 border-l-2 border-outline-variant py-1 pl-4 text-xs text-on-surface-variant"
                  aria-label={`${node.name} to ${next.name}${link?.material ? `, ${link.material}` : ''}. Evidence: ${evidence}`}
                >
                  <span aria-hidden="true" className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    {link?.material && <span>{link.material}</span>}
                    <span
                      data-testid="evidence"
                      className="inline-flex items-center gap-1 rounded-[4px] border border-outline-variant bg-surface-container-low px-1.5 py-0.5"
                    >
                      <Icon
                        name={link?.proposal_id ? 'description' : 'storage'}
                        size={12}
                        className="text-muted-icon"
                      />
                      {evidence}
                    </span>
                  </span>
                </li>
              )}
            </Fragment>
          );
        })}
      </ol>
    </li>
  );
}
