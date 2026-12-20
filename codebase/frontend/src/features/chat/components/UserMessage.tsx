import { Icon } from '@/components/ui/Icon';
import { IconButton } from '@/components/ui/IconButton';
import { copyText } from '../copyText';
import type { UserMessage as UserMessageType } from '../types';

/** Right-aligned bubble; hover reveals edit (puts the text back in the composer) and copy. */
export function UserMessage({
  message,
  onEdit,
}: {
  message: UserMessageType;
  onEdit: (text: string) => void;
}) {
  return (
    <div className="group flex items-start justify-end gap-1">
      <div className="mt-1 flex opacity-0 transition-opacity duration-200 group-focus-within:opacity-100 group-hover:opacity-100">
        <IconButton size="sm" icon="edit" label="Edit prompt" onClick={() => onEdit(message.text)} />
        <IconButton
          size="sm"
          icon="content_copy"
          label="Copy prompt"
          onClick={() => void copyText(message.text)}
        />
      </div>
      <div className="max-w-[85%] whitespace-pre-wrap break-words rounded-card rounded-tr-sm border border-outline-variant bg-surface-container px-4 py-2.5 text-base leading-6 text-on-surface sm:max-w-[75%]">
        {message.documents && message.documents.length > 0 && (
          <ul className="mb-1.5 flex flex-wrap gap-1.5" aria-label="Attached documents">
            {message.documents.map((d) => (
              <li
                key={d.id}
                className="inline-flex max-w-full items-center gap-1.5 rounded-chip border border-outline-variant bg-surface px-2 py-0.5 text-sm"
              >
                <Icon name="description" size={16} className="text-primary" />
                <span className="truncate">{d.name}</span>
              </li>
            ))}
          </ul>
        )}
        {message.text}
      </div>
    </div>
  );
}
