import { useNavigate } from 'react-router';
import { BrandText } from '@/components/brand/BrandText';
import { Skeleton } from '@/components/ui/Skeleton';
import { TextButton } from '@/components/ui/TextButton';
import { abortActiveStream } from '@/features/chat/hooks/useChatStream';
import { useChatStore } from '@/features/chat/store';
import { AgentCardView } from './AgentCardView';
import { useAgentsStore } from './store';

/** /explore: card grid built from GET /agents/agents (loaded by AppLayout). Teams add agents in the agents service. */
export function AgentsGalleryPage() {
  const agents = useAgentsStore((s) => s.agents);
  const status = useAgentsStore((s) => s.status);
  const error = useAgentsStore((s) => s.error);
  const load = useAgentsStore((s) => s.load);
  const currentId = useChatStore((s) => s.agentId);
  const setAgent = useChatStore((s) => s.setAgent);
  const navigate = useNavigate();

  return (
    <div className="min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto w-full max-w-[1040px] px-4 pb-16 pt-6 sm:px-8">
        <h1 className="text-[32px] font-normal leading-10 tracking-[-0.25px]">
          <BrandText>Agents</BrandText>
        </h1>
        <p className="mt-1 text-on-surface-variant">Pick an agent to start a conversation.</p>

        {status === 'loading' && agents.length === 0 && (
          <div className="mt-8 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[0, 1, 2].map((i) => (
              <div key={i} className="rounded-card border border-outline-variant bg-surface p-5">
                <Skeleton lines={4} />
              </div>
            ))}
          </div>
        )}

        {status === 'error' && (
          <div className="mt-8 flex flex-col items-start gap-3" role="alert">
            <p className="text-on-surface-variant">{error ?? 'Could not load agents.'}</p>
            <TextButton variant="tonal" onClick={() => void load(true)}>
              Try again
            </TextButton>
          </div>
        )}

        {agents.length > 0 && (
          <div className="mt-8 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {agents.map((a, i) => (
              <AgentCardView
                key={a.id}
                agent={a}
                index={i}
                current={a.id === currentId}
                onOpen={() => {
                  abortActiveStream();
                  setAgent(a.id);
                  navigate('/');
                }}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
