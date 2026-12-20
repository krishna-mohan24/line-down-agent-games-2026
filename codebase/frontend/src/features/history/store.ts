import { create } from 'zustand';
import { deleteSession, listSessions } from '@/lib/agentsClient';
import type { SessionSummary } from '@/lib/protocol';
import { getUserId } from '@/lib/userId';

interface HistoryState {
  items: SessionSummary[];
  loading: boolean;
  error: string | null;
  agentId: string | null;
  refresh: (agentId: string) => Promise<void>;
  remove: (sessionId: string) => Promise<void>;
}

export const useHistoryStore = create<HistoryState>()((set, get) => ({
  items: [],
  loading: false,
  error: null,
  agentId: null,

  refresh: async (agentId) => {
    set((s) => ({ loading: true, error: null, agentId, items: s.agentId === agentId ? s.items : [] }));
    try {
      const items = await listSessions(getUserId(), agentId);
      if (get().agentId === agentId) set({ items, loading: false });
    } catch (e) {
      // Ignore a late failure for an agent the user has already switched away from.
      if (get().agentId === agentId)
        set({ loading: false, error: e instanceof Error ? e.message : 'Could not load chats' });
    }
  },

  remove: async (sessionId) => {
    const { agentId, items } = get();
    if (!agentId) return;
    set({ items: items.filter((i) => i.id !== sessionId) }); // optimistic
    try {
      await deleteSession(sessionId, getUserId(), agentId);
    } catch (e) {
      set({ items }); // roll back
      throw e;
    }
  },
}));
