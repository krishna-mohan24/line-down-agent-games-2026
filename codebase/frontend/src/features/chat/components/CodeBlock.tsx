import { isValidElement, useRef, useState, type ComponentPropsWithoutRef } from 'react';
import { IconButton } from '@/components/ui/IconButton';

type PreProps = ComponentPropsWithoutRef<'pre'> & { node?: unknown };

/** Fenced code block with a language label and copy button. */
export function CodeBlock({ children, node: _node, className, ...rest }: PreProps) {
  const ref = useRef<HTMLPreElement | null>(null);
  const [copied, setCopied] = useState(false);
  const codeClass = isValidElement<{ className?: string }>(children) ? (children.props.className ?? '') : '';
  const lang = /language-([\w-]+)/.exec(codeClass)?.[1];

  const copy = async () => {
    const text = ref.current?.textContent ?? '';
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard unavailable */
    }
  };

  return (
    <div className="overflow-hidden rounded-card border border-outline-variant bg-code-surface">
      <div className="flex h-10 items-center justify-between border-b border-outline-variant pl-4 pr-1 text-xs text-on-surface-variant">
        <span className="font-medium uppercase tracking-wide">{lang ?? 'code'}</span>
        <IconButton
          size="sm"
          icon={copied ? 'check' : 'content_copy'}
          label={copied ? 'Copied' : 'Copy code'}
          onClick={copy}
        />
      </div>
      <pre
        ref={ref}
        className={`overflow-x-auto px-4 pb-4 font-mono text-[13px] leading-5 ${className ?? ''}`}
        {...rest}
      >
        {children}
      </pre>
    </div>
  );
}
