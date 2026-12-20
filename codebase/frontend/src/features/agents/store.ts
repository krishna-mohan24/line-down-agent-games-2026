import { create } from 'zustand';
import { listAgents } from '@/lib/agentsClient';
import type { AgentCard } from '@/lib/protocol';

interface AgentsState {
  agents: AgentCard[];
  status: 'idle' | 'loading' | 'ready' | 'error';
  error: string | null;
  load: (force?: boolean) => Promise<void>;
}

export const useAgentsStore = create<AgentsState>()((set, get) => ({
  agents: [],
  status: 'idle',
  error: null,
  load: async (force = false) => {
    const { status } = get();
    if (!force && (status === 'loading' || status === 'ready')) return;
    set({ status: 'loading', error: null });
    try {
      set({ agents: await listAgents(), status: 'ready' });
    } catch (e) {
      set({ status: 'error', error: e instanceof Error ? e.message : 'Could not load agents' });
    }
  },
}));
