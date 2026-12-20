import { config } from './config';
import { requestJson, withQuery } from './http';
import {
  CHAT_EVENT_TYPES,
  type AgentCard,
  type ChatEvent,
  type ChatStreamRequest,
  type ItemsResponse,
  type SessionDetail,
  type SessionSummary,
} from './protocol';
import { postSse } from './sse';

const base = config.agentsBase;

/** Parse one SSE frame into a typed protocol event; unknown events and bad JSON are dropped. */
export function toChatEvent(event: string, data: string): ChatEvent | null {
  if (!(CHAT_EVENT_TYPES as readonly string[]).includes(event)) return null;
  try {
    return { type: event, data: JSON.parse(data) as unknown } as unknown as ChatEvent;
  } catch {
    return null;
  }
}

/** Stream one chat turn. Resolves when the stream ends; rejects on HTTP/network errors or abort. */
export function streamChat(
  request: ChatStreamRequest,
  onEvent: (event: ChatEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  return postSse(
    `${base}/chat/stream`,
    request,
    (frame) => {
      const ev = toChatEvent(frame.event, frame.data);
      if (ev) onEvent(ev);
    },
    signal,
  );
}

export async function listAgents(): Promise<AgentCard[]> {
  const res = await requestJson<ItemsResponse<AgentCard>>(`${base}/agents`);
  return res.items;
}

export async function listSessions(userId: string, agentId: string): Promise<SessionSummary[]> {
  const res = await requestJson<ItemsResponse<SessionSummary>>(
    withQuery(`${base}/sessions`, { user_id: userId, agent_id: agentId }),
  );
  return res.items;
}

export function getSession(sessionId: string, userId: string, agentId: string): Promise<SessionDetail> {
  return requestJson<SessionDetail>(
    withQuery(`${base}/sessions/${encodeURIComponent(sessionId)}`, { user_id: userId, agent_id: agentId }),
  );
}

export function deleteSession(sessionId: string, userId: string, agentId: string): Promise<void> {
  return requestJson<void>(
    withQuery(`${base}/sessions/${encodeURIComponent(sessionId)}`, { user_id: userId, agent_id: agentId }),
    { method: 'DELETE' },
  );
}
