import { create } from 'zustand';

export interface ToastItem {
  id: number;
  message: string;
}

interface ToastState {
  toasts: ToastItem[];
  dismiss: (id: number) => void;
}

let nextId = 1;

export const useToastStore = create<ToastState>()((set) => ({
  toasts: [],
  dismiss: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
}));

/** Show a snackbar for ~3 s. */
export function toast(message: string): void {
  const id = nextId++;
  useToastStore.setState((s) => ({ toasts: [...s.toasts.slice(-2), { id, message }] }));
  window.setTimeout(() => useToastStore.getState().dismiss(id), 3200);
}
