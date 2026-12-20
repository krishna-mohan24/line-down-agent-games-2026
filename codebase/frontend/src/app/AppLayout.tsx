import { useCallback, useEffect, useState } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router';
import { AppShell } from '@/components/layout/AppShell';
import { TopBar } from '@/components/layout/TopBar';
import { Avatar } from '@/components/ui/Avatar';
import { AgentPicker } from '@/features/agents/AgentPicker';
import { useAgentsStore } from '@/features/agents/store';
import { abortActiveStream } from '@/features/chat/hooks/useChatStream';
import { useChatStore } from '@/features/chat/store';
import { useHistoryStore } from '@/features/history/store';
import { NavContent } from './NavContent';

const NAV_KEY = 'ma-nav-expanded';
const desktop = () => window.matchMedia('(min-width: 768px)').matches;

function readNavPref(): boolean {
  try {
    return localStorage.getItem(NAV_KEY) !== 'false';
  } catch {
    return true;
  }
}

/** App frame: wires features (agents, history, chat) into the app-agnostic shell. */
export function AppLayout() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [navExpanded, setNavExpanded] = useState(readNavPref);
  const [mobileOpen, setMobileOpen] = useState(false);

  const agentId = useChatStore((s) => s.agentId);
  const sessionId = useChatStore((s) => s.sessionId);
  const setAgent = useChatStore((s) => s.setAgent);
  const agents = useAgentsStore((s) => s.agents);
  const agentsStatus = useAgentsStore((s) => s.status);

  useEffect(() => {
    void useAgentsStore.getState().load();
  }, []);

  useEffect(() => {
    void useHistoryStore.getState().refresh(agentId);
  }, [agentId]);

  // A stored agent id that the service no longer offers falls back to the first agent.
  useEffect(() => {
    if (agentsStatus === 'ready' && agents.length > 0 && !agents.some((a) => a.id === agentId)) {
      setAgent(agents[0].id);
    }
  }, [agentsStatus, agents, agentId, setAgent]);

  const go = useCallback(
    (path: string) => {
      setMobileOpen(false);
      navigate(path);
    },
    [navigate],
  );

  const newChat = useCallback(() => {
    abortActiveStream();
    useChatStore.getState().newChat();
    go('/');
  }, [go]);

  const selectAgent = useCallback(
    (id: string) => {
      abortActiveStream();
      setAgent(id);
      go('/');
    },
    [go, setAgent],
  );

  // Global shortcuts: Ctrl/⌘+Shift+O new chat; Esc closes the Sources panel.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === 'o') {
        e.preventDefault();
        newChat();
      } else if (e.key === 'Escape' && useChatStore.getState().sourcesPanel) {
        useChatStore.getState().closeSources();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [newChat]);

  const toggleNav = () => {
    if (desktop()) {
      setNavExpanded((v) => {
        try {
          localStorage.setItem(NAV_KEY, String(!v));
        } catch {
          /* storage blocked */
        }
        return !v;
      });
    } else {
      setMobileOpen(true);
    }
  };

  return (
    <AppShell
      navExpanded={navExpanded}
      mobileNavOpen={mobileOpen}
      onCloseMobileNav={() => setMobileOpen(false)}
      renderNav={(expanded) => (
        <NavContent
          expanded={expanded}
          pathname={pathname}
          agents={agents}
          currentAgentId={agentId}
          activeSessionId={sessionId}
          onNewChat={newChat}
          onSelectAgent={selectAgent}
          onExplore={() => go('/explore')}
          onOpenSession={(id) => go(`/c/${encodeURIComponent(id)}`)}
          onDeletedActive={newChat}
        />
      )}
      topBar={
        <TopBar
          onMenu={toggleNav}
          menuLabel={navExpanded ? 'Collapse menu' : 'Expand menu'}
          onLogoClick={newChat}
          center={
            <AgentPicker
              agents={agents}
              currentId={agentId}
              onSelect={selectAgent}
              onExplore={() => go('/explore')}
            />
          }
          end={<Avatar label="Signed in anonymously" />}
        />
      }
    >
      <Outlet />
    </AppShell>
  );
}
