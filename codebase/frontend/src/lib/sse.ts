import { errorFromResponse } from './http';

/**
 * Minimal Server-Sent Events client over fetch (POST bodies are not possible with EventSource).
 * Handles frames split across chunks, multi-line data, CRLF, `:` comment heartbeats and AbortController.
 */
export interface SseFrame {
  event: string;
  data: string;
}

export interface SseParser {
  push(chunk: string): void;
  /** End of stream: dispatches a final frame that was not followed by a blank line. */
  flush(): void;
}

export function createSseParser(onFrame: (frame: SseFrame) => void): SseParser {
  let buffer = '';
  let event = '';
  let data: string[] = [];

  const dispatch = () => {
    if (data.length > 0) onFrame({ event: event || 'message', data: data.join('\n') });
    event = '';
    data = [];
  };

  const processLine = (line: string) => {
    if (line === '') return dispatch();
    if (line.startsWith(':')) return; // comment, e.g. ": ping"
    const colon = line.indexOf(':');
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? '' : line.slice(colon + 1);
    if (value.startsWith(' ')) value = value.slice(1);
    if (field === 'event') event = value;
    else if (field === 'data') data.push(value);
    // `id` and `retry` are not used by this protocol.
  };

  return {
    push(chunk) {
      buffer += chunk;
      // A trailing "\r" may be the first half of "\r\n": hold it until the next chunk.
      const holdCR = buffer.endsWith('\r');
      const lines = (holdCR ? buffer.slice(0, -1) : buffer).split(/\r\n|\r|\n/);
      buffer = (lines.pop() ?? '') + (holdCR ? '\r' : '');
      for (const line of lines) processLine(line);
    },
    flush() {
      const rest = buffer.replace(/\r$/, '');
      buffer = '';
      if (rest) processLine(rest);
      dispatch();
    },
  };
}

/** POST `body` as JSON and call `onFrame` for every SSE frame until the stream ends or `signal` aborts. */
export async function postSse(
  url: string,
  body: unknown,
  onFrame: (frame: SseFrame) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) throw await errorFromResponse(res);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  const parser = createSseParser(onFrame);
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      parser.push(decoder.decode(value, { stream: true }));
    }
    parser.push(decoder.decode());
    parser.flush();
  } finally {
    reader.releaseLock();
  }
}
