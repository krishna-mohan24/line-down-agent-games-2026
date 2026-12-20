import { uploadDocument } from '@/lib/apiClient';
import { HttpError } from '@/lib/http';
import { useChatStore } from './store';

/** Contract limits for POST /api/documents; the server checks again (bytes, pages). */
export const MAX_DOCUMENT_BYTES = 10 * 1024 * 1024;
export const DOCUMENT_TYPES = ['image/png', 'image/jpeg', 'application/pdf'] as const;
export const DOCUMENT_ACCEPT = '.png,.jpg,.jpeg,.pdf,image/png,image/jpeg,application/pdf';
const EXTENSIONS = /\.(png|jpe?g|pdf)$/i;

/** Sent as the message when a document goes with no text (the contract needs 1–4000 characters). */
export const DOCUMENT_PROMPT = 'Read the attached document and propose the supplier links it shows.';

/** Client-side check before uploading: type and size. Returns the message to show, or null when the file is fine. */
export function checkDocumentFile(file: File): string | null {
  const typeOk = file.type
    ? (DOCUMENT_TYPES as readonly string[]).includes(file.type)
    : EXTENSIONS.test(file.name);
  if (!typeOk) return `“${file.name}” can't be read here. Upload a PNG, JPEG or PDF.`;
  if (file.size === 0) return `“${file.name}” is empty.`;
  if (file.size > MAX_DOCUMENT_BYTES) {
    const mb = (file.size / (1024 * 1024)).toFixed(1);
    return `“${file.name}” is ${mb} MB. The limit is 10 MB.`;
  }
  return null;
}

/** At most this many documents go with one message (the agents service accepts the same number). */
export const MAX_ATTACHMENTS = 5;

const controllers = new Map<string, AbortController>();
let counter = 0;

/**
 * Check, then upload `file` and add it to the composer's attachments. The documents already attached are never
 * touched by a refusal or a failure; each error names the file it is about (F8).
 */
export async function attachDocument(file: File): Promise<void> {
  const store = useChatStore.getState();
  if (store.attachments.length >= MAX_ATTACHMENTS) {
    store.setAttachmentError(
      `“${file.name}” was not added. You can attach up to ${MAX_ATTACHMENTS} documents to one message; the ones already attached are unchanged.`,
    );
    return;
  }
  const problem = checkDocumentFile(file);
  if (problem) {
    store.setAttachmentError(problem);
    return;
  }
  const key = `att-${++counter}`;
  const controller = new AbortController();
  controllers.set(key, controller);
  store.addAttachment({ key, name: file.name, status: 'uploading', documentId: null });
  try {
    const doc = await uploadDocument(file, controller.signal);
    if (controller.signal.aborted) return;
    const state = useChatStore.getState();
    if (state.attachments.some((a) => a.key !== key && a.documentId === doc.id)) {
      // The same file again: the server returned the same document, which is read and shown once (AC5).
      state.removeAttachmentByKey(key);
      state.setAttachmentError(`“${file.name}” is already attached.`);
      return;
    }
    state.updateAttachment(key, { name: doc.filename || file.name, status: 'ready', documentId: doc.id });
  } catch (e) {
    if (controller.signal.aborted) return;
    // The server's message is shown verbatim, after the file's name: it names what works (F8).
    const message = e instanceof HttpError ? e.message : 'The upload failed. Try again.';
    const state = useChatStore.getState();
    state.removeAttachmentByKey(key);
    state.setAttachmentError(`“${file.name}”: ${message}`);
  } finally {
    controllers.delete(key);
  }
}

/** Remove one attachment (cancels its upload if still going). */
export function removeAttachment(key: string): void {
  controllers.get(key)?.abort();
  controllers.delete(key);
  useChatStore.getState().removeAttachmentByKey(key);
}
