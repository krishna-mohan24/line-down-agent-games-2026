import { memo, useMemo } from 'react';
import Markdown, { type Components } from 'react-markdown';
import rehypeHighlight from 'rehype-highlight';
import remarkGfm from 'remark-gfm';
import type { Source } from '../types';
import { CitationChip } from './CitationChip';
import { CodeBlock } from './CodeBlock';

// [1], [1][2] or a group like [1, 2]; not markdown links ([1](url)) or reference definitions ([1]: https://…).
// A citation before a colon ("two cues [1]:") is still a citation.
const CITE = /\[(\d{1,3}(?:\s*,\s*\d{1,3})*)\](?!\(|:[ \t]*\S+:\/\/)/g;

/** Turn inline [n] and [n, m] citations into #cite-n links (outside fenced code), so `a` can render them as chips. */
export function linkifyCitations(md: string): string {
  return md
    .split(/(```[\s\S]*?(?:```|$))/g)
    .map((part, i) =>
      i % 2 === 1
        ? part
        : part.replace(CITE, (_m, group: string) =>
            group
              .split(',')
              .map((n) => `[${n.trim()}](#cite-${n.trim()})`)
              .join(''),
          ),
    )
    .join('');
}

export interface AnswerMarkdownProps {
  text: string;
  messageId: string;
  sources: Source[];
  streaming?: boolean;
}

/** Streaming-safe markdown answer with GFM tables, highlighted code and citation chips. */
export const AnswerMarkdown = memo(function AnswerMarkdown({
  text,
  messageId,
  sources,
  streaming,
}: AnswerMarkdownProps) {
  const components = useMemo<Components>(
    () => ({
      a: ({ href, children, node: _node, ...rest }) => {
        const m = href ? /^#cite-(\d+)$/.exec(href) : null;
        if (m) {
          const n = Number(m[1]);
          return <CitationChip n={n} messageId={messageId} title={sources.find((s) => s.n === n)?.title} />;
        }
        return (
          <a href={href} target="_blank" rel="noopener noreferrer" {...rest}>
            {children}
          </a>
        );
      },
      pre: (props) => <CodeBlock {...props} />,
      table: ({ node: _node, ...rest }) => (
        <div className="table-wrap">
          <table {...rest} />
        </div>
      ),
    }),
    [messageId, sources],
  );

  const source = useMemo(() => linkifyCitations(text), [text]);

  return (
    <div className={`answer text-base leading-7 text-on-surface ${streaming ? 'streaming-caret' : ''}`}>
      <Markdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeHighlight]} components={components}>
        {source}
      </Markdown>
    </div>
  );
});
