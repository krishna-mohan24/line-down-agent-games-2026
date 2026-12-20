import { Icon } from '@/components/ui/Icon';
import { TextButton } from '@/components/ui/TextButton';
import type { ProtocolError } from '../types';

/** Inline error with Retry. Network drops read "Connection lost — retry". */
export function ErrorCard({
  error,
  onRetry,
  canRetry,
}: {
  error: ProtocolError;
  onRetry: () => void;
  canRetry: boolean;
}) {
  const network = error.code === 'network' || error.code === 'timeout';
  return (
    <div
      role="alert"
      className="mt-2 flex items-start gap-3 rounded-card border border-error/50 border-l-4 border-l-error bg-error-container px-4 py-3 text-on-error-container animate-fade-in"
    >
      <Icon name={network ? 'wifi_off' : 'error'} size={20} className="mt-0.5 text-error" />
      <div className="min-w-0 flex-1 text-sm">
        <p className="font-medium">
          {network ? 'Connection lost — retry' : error.message || 'Something went wrong'}
        </p>
        {!network && error.retryable && (
          <p className="mt-0.5 opacity-80">This is usually temporary. Trying again often works.</p>
        )}
      </div>
      {canRetry && (
        <TextButton
          onClick={onRetry}
          className="-my-1 shrink-0 text-on-error-container! hover:bg-on-error-container/10!"
        >
          Retry
        </TextButton>
      )}
    </div>
  );
}
