import { describe, expect, it } from 'vitest';
import { createSseParser, type SseFrame } from '@/lib/sse';
import { toChatEvent } from '@/lib/agentsClient';

function collect(chunks: string[], flush = true): SseFrame[] {
  const frames: SseFrame[] = [];
  const parser = createSseParser((f) => frames.push(f));
  for (const c of chunks) parser.push(c);
  if (flush) parser.flush();
  return frames;
}

describe('createSseParser', () => {
  it('reassembles a frame split across chunks', () => {
    const frames = collect(['event: te', 'xt\nda', 'ta: {"delta":"hel', 'lo"}\n', '\n']);
    expect(frames).toEqual([{ event: 'text', data: '{"delta":"hello"}' }]);
  });

  it('emits several events from one chunk, in order', () => {
    const frames = collect([
      'event: session\ndata: {"session_id":"s1","title":"Hi"}\n\nevent: text\ndata: {"delta":"a"}\n\nevent: text\ndata: {"delta":"b"}\n\n',
    ]);
    expect(frames.map((f) => f.event)).toEqual(['session', 'text', 'text']);
    expect(JSON.parse(frames[2].data)).toEqual({ delta: 'b' });
  });

  it('ignores ": ping" heartbeat comments, including between frames', () => {
    const frames = collect([': ping\n\n', 'event: text\n: ping\ndata: {"delta":"x"}\n\n', ': ping\n\n']);
    expect(frames).toEqual([{ event: 'text', data: '{"delta":"x"}' }]);
  });

  it('dispatches trailing data without a final blank line on flush', () => {
    expect(collect(['event: done\ndata: {"ok":true}'], false)).toEqual([]);
    expect(collect(['event: done\ndata: {"ok":true}'])).toEqual([{ event: 'done', data: '{"ok":true}' }]);
  });

  it('handles CRLF line endings split between chunks', () => {
    const frames = collect(['event: text\r', '\ndata: {"delta":"y"}\r\n\r', '\n']);
    expect(frames).toEqual([{ event: 'text', data: '{"delta":"y"}' }]);
  });

  it('joins multi-line data with newlines and defaults the event name', () => {
    expect(collect(['data: line1\ndata: line2\n\n'])).toEqual([{ event: 'message', data: 'line1\nline2' }]);
  });
});

describe('toChatEvent', () => {
  it('types known events and drops unknown ones or bad JSON', () => {
    expect(toChatEvent('text', '{"delta":"hi"}')).toEqual({ type: 'text', data: { delta: 'hi' } });
    expect(toChatEvent('mystery', '{}')).toBeNull();
    expect(toChatEvent('text', '{not json')).toBeNull();
  });
});
