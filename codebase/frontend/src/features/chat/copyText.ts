import { toast } from '@/components/ui/toastStore';

/** Copy text to the clipboard and confirm with a snackbar. */
export async function copyText(text: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(text);
    toast('Copied to clipboard');
  } catch {
    toast("Couldn't copy");
  }
}
