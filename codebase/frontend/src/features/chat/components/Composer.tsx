import clsx from 'clsx';
import { AnimatePresence, motion } from 'motion/react';
import { useRef, useState, type KeyboardEvent } from 'react';
import { Chip } from '@/components/ui/Chip';
import { IconButton } from '@/components/ui/IconButton';
import { Icon } from '@/components/ui/Icon';
import { Menu } from '@/components/ui/Menu';
import { MenuItem } from '@/components/ui/MenuItem';
import { Spinner } from '@/components/ui/Spinner';
import type { AgentTool } from '@/lib/protocol';
import { DOCUMENT_ACCEPT } from '../attachDocument';
import type { ComposerAttachment } from '../store';
import { useAutoGrow } from '../hooks/useAutoGrow';
import { useSpeechRecognition } from '../hooks/useSpeechRecognition';
import { SendStopButton } from './SendStopButton';

const DEFAULT_PLACEHOLDER = 'Ask Miracle Assistant';

export interface ComposerProps {
  value: string;
  onChange: (value: string) => void;
  onSend: (text: string) => void;
  onStop: () => void;
  streaming: boolean;
  /** Agent-suggested next prompt; shown as the placeholder and accepted with Tab or →. */
  suggestion?: string | null;
  tools?: AgentTool[];
  autoFocus?: boolean;
  /** Documents attached for the next turn. Attaching is offered only when `onAttach` is set. */
  attachments?: ComposerAttachment[];
  attachmentError?: string | null;
  onAttach?: (file: File) => void;
  onRemoveAttachment?: (key: string) => void;
}

/** Pill composer: auto-grow, Enter to send, send ↔ stop morph, Tools menu and mic. */
export function Composer({
  value,
  onChange,
  onSend,
  onStop,
  streaming,
  suggestion,
  tools = [],
  autoFocus,
  attachments = [],
  attachmentError = null,
  onAttach,
  onRemoveAttachment,
}: ComposerProps) {
  const ref = useRef<HTMLTextAreaElement | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [focused, setFocused] = useState(false);
  useAutoGrow(ref, value);

  const speech = useSpeechRecognition((t) => onChange(value ? `${value} ${t}` : t));
  const placeholder = suggestion || DEFAULT_PLACEHOLDER;
  const canAccept = value.length === 0 && !!suggestion;
  const uploading = attachments.some((a) => a.status === 'uploading');
  const hasReady = attachments.some((a) => a.status === 'ready');
  const canSend = (value.trim().length > 0 || hasReady) && !streaming && !uploading;

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (canAccept && suggestion && (e.key === 'Tab' || e.key === 'ArrowRight') && !e.shiftKey) {
      e.preventDefault();
      onChange(suggestion);
      return;
    }
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (canSend) onSend(value);
    }
  };

  return (
    <div
      className={clsx(
        'rounded-card border bg-surface px-2 pb-2 pt-3 transition-[border-color,box-shadow] duration-200',
        focused ? 'border-accent shadow-composer' : 'border-outline shadow-none',
      )}
    >
      {(attachments.length > 0 || attachmentError) && (
        <div className="mb-2 flex flex-wrap items-center gap-2 px-2">
          {attachments.map((a) => (
            <span
              key={a.key}
              role="status"
              className="inline-flex max-w-full items-center gap-1.5 rounded-chip border border-outline-variant bg-surface-container-low py-0.5 pl-2 pr-0.5 text-sm text-on-surface"
            >
              {a.status === 'uploading' ? (
                <Spinner size={14} label="Uploading" />
              ) : (
                <Icon name="description" size={16} className="text-primary" />
              )}
              <span className="max-w-[16rem] truncate" title={a.name}>
                {a.name}
              </span>
              <span className="text-xs text-on-surface-variant">
                {a.status === 'uploading' ? 'Uploading…' : 'Attached'}
              </span>
              {onRemoveAttachment && (
                <IconButton
                  size="sm"
                  icon="close"
                  label={`Remove ${a.name}`}
                  onClick={() => onRemoveAttachment(a.key)}
                  className="h-6! w-6!"
                />
              )}
            </span>
          ))}
          {attachmentError && (
            <p role="alert" className="flex items-start gap-1.5 text-sm text-on-error-container">
              <Icon name="error" size={16} className="mt-1 text-error" />
              {attachmentError}
            </p>
          )}
        </div>
      )}

      <div className="relative px-3">
        {/* Cross-fading placeholder (the native one cannot animate). */}
        <AnimatePresence initial={false}>
          {value.length === 0 && (
            <motion.span
              key={placeholder}
              aria-hidden="true"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.25 }}
              className="pointer-events-none absolute inset-x-3 top-0 truncate text-base leading-6 text-on-surface-variant"
            >
              {placeholder}
            </motion.span>
          )}
        </AnimatePresence>
        <textarea
          ref={ref}
          id="composer-input"
          rows={1}
          value={value}
          autoFocus={autoFocus}
          aria-label="Message Miracle Assistant"
          aria-describedby={canAccept ? 'composer-hint' : undefined}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          maxLength={4000}
          className="block max-h-48 w-full resize-none bg-transparent text-base leading-6 text-on-surface outline-none focus-visible:outline-none"
        />
      </div>

      <div className="mt-2 flex items-center gap-1">
        {onAttach && (
          <>
            <IconButton
              icon="attach_file"
              label="Attach documents (PNG, JPEG or PDF, up to 10 MB each, up to 5)"
              onClick={() => fileRef.current?.click()}
              disabled={streaming}
            />
            <input
              ref={fileRef}
              type="file"
              multiple
              accept={DOCUMENT_ACCEPT}
              className="sr-only"
              tabIndex={-1}
              aria-hidden="true"
              data-testid="composer-file"
              onChange={(e) => {
                const files = Array.from(e.target.files ?? []);
                e.target.value = '';
                for (const file of files) onAttach(file);
              }}
            />
          </>
        )}
        {tools.length > 0 && (
          <Menu
            label="Tools"
            placement="top"
            trigger={(props, open) => (
              <Chip {...props} icon="page_info" selected={open} className="border-transparent">
                Tools
              </Chip>
            )}
          >
            <div className="px-4 pb-1 pt-1 text-xs font-medium text-on-surface-variant">
              This agent can use
            </div>
            {tools.map((t) => (
              <MenuItem key={t.name} icon="build" description={t.description}>
                {t.label}
              </MenuItem>
            ))}
          </Menu>
        )}

        <div className="flex-1" />

        <AnimatePresence>
          {canAccept && (
            <motion.span
              id="composer-hint"
              initial={{ opacity: 0, x: 4 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0 }}
              className="mr-1 hidden items-center gap-1 rounded-chip px-1.5 text-xs text-on-surface-variant sm:inline-flex"
            >
              <kbd className="rounded border border-outline-variant px-1 font-sans text-[11px]">Tab ↹</kbd> to
              use
            </motion.span>
          )}
        </AnimatePresence>

        {speech.supported && (
          <IconButton
            icon={speech.listening ? 'graphic_eq' : 'mic'}
            label={speech.listening ? 'Stop dictation' : 'Use microphone'}
            selected={speech.listening}
            onClick={speech.toggle}
          />
        )}

        <SendStopButton
          streaming={streaming}
          canSend={canSend}
          onSend={() => onSend(value)}
          onStop={onStop}
        />
      </div>
    </div>
  );
}
