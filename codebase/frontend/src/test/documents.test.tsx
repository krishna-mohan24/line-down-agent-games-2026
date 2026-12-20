import { act, fireEvent, render, screen } from '@testing-library/react';
import { useEffect } from 'react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { attachDocument, DOCUMENT_PROMPT, removeAttachment } from '@/features/chat/attachDocument';
import { Composer } from '@/features/chat/components/Composer';
import { useChatStream } from '@/features/chat/hooks/useChatStream';
import { useChatStore } from '@/features/chat/store';

const pdf = (bytes = 1024, name = 'brightline-subtier.pdf') =>
  new File([new Uint8Array(bytes)], name, { type: 'application/pdf' });

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal('fetch', fetchMock);
  useChatStore.getState().newChat();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function ComposerFromStore({ onSend = () => {} }: { onSend?: (t: string) => void }) {
  const s = useChatStore();
  return (
    <Composer
      value={s.draft}
      onChange={s.setDraft}
      onSend={onSend}
      onStop={() => {}}
      streaming={false}
      attachments={s.attachments}
      attachmentError={s.attachmentError}
      onAttach={(f) => void attachDocument(f)}
      onRemoveAttachment={removeAttachment}
    />
  );
}

function Probe({ onReady }: { onReady: (send: (t: string) => Promise<void>) => void }) {
  const { send } = useChatStream();
  useEffect(() => {
    // A block body: returning onReady's value would make React call it as the cleanup on unmount.
    onReady(send);
  }, [send, onReady]);
  return null;
}

describe('document upload', () => {
  it('uploads to POST /api/documents and shows a removable chip; Send works with no text', async () => {
    fetchMock.mockResolvedValueOnce(
      json(201, {
        id: 'doc-1',
        filename: 'brightline-subtier.pdf',
        mime: 'application/pdf',
        page_count: 1,
        deduplicated: false,
      }),
    );
    render(<ComposerFromStore />);
    const input = screen.getByTestId('composer-file') as HTMLInputElement;
    expect(input.accept).toContain('application/pdf');
    expect(screen.getByRole('button', { name: /Attach documents/ })).toBeTruthy();

    await act(async () => {
      fireEvent.change(input, { target: { files: [pdf()] } });
    });

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/documents');
    expect(init?.method).toBe('POST');
    expect((init?.body as FormData).get('file')).toBeInstanceOf(File);
    expect(useChatStore.getState().attachments).toEqual([
      expect.objectContaining({ name: 'brightline-subtier.pdf', status: 'ready', documentId: 'doc-1' }),
    ]);
    expect(screen.getByRole('status').textContent).toContain('brightline-subtier.pdf');
    expect((screen.getByRole('button', { name: 'Send message' }) as HTMLButtonElement).disabled).toBe(false);

    fireEvent.click(screen.getByRole('button', { name: 'Remove brightline-subtier.pdf' }));
    expect(useChatStore.getState().attachments).toEqual([]);
  });

  it("shows the server's 422 message verbatim (F8)", async () => {
    const message = 'This PDF has 7 pages. Upload at most 5 pages.';
    fetchMock.mockResolvedValueOnce(
      json(422, { error: { code: 'too_many_pages', message, retryable: false } }),
    );
    render(<ComposerFromStore />);
    await act(async () => {
      fireEvent.change(screen.getByTestId('composer-file'), { target: { files: [pdf()] } });
    });
    expect(useChatStore.getState().attachments).toEqual([]);
    expect(screen.getByRole('alert').textContent).toBe(`“brightline-subtier.pdf”: ${message}`);
  });

  it('rejects a file over 10 MB, or of another type, before uploading', async () => {
    render(<ComposerFromStore />);
    await act(async () => {
      fireEvent.change(screen.getByTestId('composer-file'), {
        target: { files: [pdf(10 * 1024 * 1024 + 1, 'scan.pdf')] },
      });
    });
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByRole('alert').textContent).toBe('“scan.pdf” is 10.0 MB. The limit is 10 MB.');

    await act(async () => {
      await attachDocument(new File(['x'], 'notes.docx', { type: 'application/msword' }));
    });
    expect(fetchMock).not.toHaveBeenCalled();
    expect(useChatStore.getState().attachmentError).toBe(
      "“notes.docx” can't be read here. Upload a PNG, JPEG or PDF.",
    );
  });

  it('sends document_ids with the next chat turn, with a default prompt when there is no text', async () => {
    useChatStore
      .getState()
      .addAttachment({ key: 'k1', name: 'brightline-subtier.pdf', status: 'ready', documentId: 'doc-1' });
    fetchMock.mockResolvedValueOnce(
      new Response(
        'event: done\ndata: {"message_id":"m-1","usage":{"input_tokens":0,"output_tokens":0,"llm_calls":0},"latency_ms":1,"model":"m"}\n\n',
        { status: 200, headers: { 'Content-Type': 'text/event-stream' } },
      ),
    );
    let send: ((t: string) => Promise<void>) | null = null;
    render(
      <MemoryRouter>
        <Probe onReady={(fn) => (send = fn)} />
      </MemoryRouter>,
    );
    await act(async () => {
      await send!('');
    });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/agents/chat/stream');
    const body = JSON.parse(init?.body as string);
    expect(body.document_ids).toEqual(['doc-1']);
    expect(body.message).toBe(DOCUMENT_PROMPT);
    const state = useChatStore.getState();
    expect(state.attachments).toEqual([]);
    expect(state.messages[0]).toMatchObject({
      role: 'user',
      documents: [{ id: 'doc-1', name: 'brightline-subtier.pdf' }],
    });
  });

  it('ignores a send with no message and no document instead of throwing', async () => {
    let send: ((t: string) => Promise<void>) | null = null;
    render(
      <MemoryRouter>
        <Probe onReady={(fn) => (send = fn)} />
      </MemoryRouter>,
    );
    await act(async () => {
      await (send as unknown as (t?: string) => Promise<void>)(undefined);
    });
    expect(fetchMock).not.toHaveBeenCalled();
    expect(useChatStore.getState().messages).toEqual([]);
  });

  describe('several documents in one message (BL-011)', () => {
    const doc = (id: string, filename: string) =>
      json(201, { id, filename, mime: 'application/pdf', page_count: 1, deduplicated: false });
    const attach = async (...files: File[]) => {
      await act(async () => {
        fireEvent.change(screen.getByTestId('composer-file'), { target: { files } });
      });
    };

    it('keeps the first file when a second is attached, each with its own remove button', async () => {
      fetchMock.mockResolvedValueOnce(doc('d1', 'one.pdf')).mockResolvedValueOnce(doc('d2', 'two.pdf'));
      render(<ComposerFromStore />);
      await attach(pdf(10, 'one.pdf'));
      await attach(pdf(10, 'two.pdf'));
      expect(useChatStore.getState().attachments.map((a) => a.documentId)).toEqual(['d1', 'd2']);
      expect(screen.getAllByRole('status')).toHaveLength(2);
      fireEvent.click(screen.getByRole('button', { name: 'Remove one.pdf' }));
      expect(useChatStore.getState().attachments.map((a) => a.documentId)).toEqual(['d2']);
    });

    it('takes several files chosen at once', async () => {
      fetchMock.mockResolvedValueOnce(doc('d1', 'one.pdf')).mockResolvedValueOnce(doc('d2', 'two.pdf'));
      render(<ComposerFromStore />);
      await attach(pdf(10, 'one.pdf'), pdf(10, 'two.pdf'));
      expect(useChatStore.getState().attachments).toHaveLength(2);
    });

    it('refuses a sixth file with the limit in the message and leaves the five unchanged', async () => {
      for (let i = 1; i <= 5; i++) fetchMock.mockResolvedValueOnce(doc(`d${i}`, `f${i}.pdf`));
      render(<ComposerFromStore />);
      for (let i = 1; i <= 5; i++) await attach(pdf(10, `f${i}.pdf`));
      await attach(pdf(10, 'f6.pdf'));
      expect(fetchMock).toHaveBeenCalledTimes(5);
      expect(useChatStore.getState().attachments.map((a) => a.documentId)).toEqual([
        'd1',
        'd2',
        'd3',
        'd4',
        'd5',
      ]);
      expect(screen.getByRole('alert').textContent).toContain('up to 5 documents');
      expect(screen.getByRole('alert').textContent).toContain('f6.pdf');
    });

    it('a rejected file names itself and the other files stay', async () => {
      fetchMock
        .mockResolvedValueOnce(doc('d1', 'one.pdf'))
        .mockResolvedValueOnce(
          json(422, {
            error: { code: 'too_many_pages', message: 'This PDF has 7 pages.', retryable: false },
          }),
        )
        .mockResolvedValueOnce(doc('d3', 'three.pdf'));
      render(<ComposerFromStore />);
      await attach(pdf(10, 'one.pdf'), pdf(10, 'big.pdf'), pdf(10, 'three.pdf'));
      expect(useChatStore.getState().attachments.map((a) => a.documentId)).toEqual(['d1', 'd3']);
      expect(screen.getByRole('alert').textContent).toBe('“big.pdf”: This PDF has 7 pages.');
    });

    it('the same file twice is shown and sent once', async () => {
      fetchMock.mockResolvedValueOnce(doc('d1', 'one.pdf')).mockResolvedValueOnce(doc('d1', 'one.pdf'));
      render(<ComposerFromStore />);
      await attach(pdf(10, 'one.pdf'));
      await attach(pdf(10, 'one.pdf'));
      expect(useChatStore.getState().attachments).toHaveLength(1);
      expect(screen.getByRole('alert').textContent).toContain('already attached');
    });

    it('Send waits while any upload is going, then sends every ready id in order', async () => {
      let finish: (r: Response) => void = () => {};
      fetchMock
        .mockResolvedValueOnce(doc('d1', 'one.pdf'))
        .mockReturnValueOnce(new Promise<Response>((r) => (finish = r)));
      render(<ComposerFromStore />);
      await attach(pdf(10, 'one.pdf'), pdf(10, 'two.pdf'));
      expect((screen.getByRole('button', { name: 'Send message' }) as HTMLButtonElement).disabled).toBe(true);
      await act(async () => finish(doc('d2', 'two.pdf')));
      expect((screen.getByRole('button', { name: 'Send message' }) as HTMLButtonElement).disabled).toBe(
        false,
      );

      fetchMock.mockResolvedValueOnce(
        new Response(
          'event: done\ndata: {"message_id":"m-1","usage":{"input_tokens":0,"output_tokens":0,"llm_calls":0},"latency_ms":1,"model":"m"}\n\n',
          { status: 200, headers: { 'Content-Type': 'text/event-stream' } },
        ),
      );
      let send: ((t: string) => Promise<void>) | null = null;
      render(
        <MemoryRouter>
          <Probe onReady={(fn) => (send = fn)} />
        </MemoryRouter>,
      );
      await act(async () => {
        await send!('');
      });
      const body = JSON.parse(fetchMock.mock.calls[2][1]?.body as string);
      expect(body.document_ids).toEqual(['d1', 'd2']);
      expect(useChatStore.getState().attachments).toEqual([]);
      expect(useChatStore.getState().messages[0]).toMatchObject({
        documents: [
          { id: 'd1', name: 'one.pdf' },
          { id: 'd2', name: 'two.pdf' },
        ],
      });
    });
  });
});
