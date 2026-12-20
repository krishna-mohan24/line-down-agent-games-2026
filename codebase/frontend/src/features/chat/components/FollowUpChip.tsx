import { Chip } from '@/components/ui/Chip';

/** The agent's suggested next question, under the last answer. */
export function FollowUpChip({
  suggestion,
  onPick,
  disabled,
}: {
  suggestion: string;
  onPick: (s: string) => void;
  disabled?: boolean;
}) {
  return (
    <div className="mt-4 animate-fade-in">
      <Chip
        icon="subdirectory_arrow_right"
        onClick={() => onPick(suggestion)}
        disabled={disabled}
        className="h-auto min-h-9 py-1.5 text-left"
      >
        {suggestion}
      </Chip>
    </div>
  );
}
