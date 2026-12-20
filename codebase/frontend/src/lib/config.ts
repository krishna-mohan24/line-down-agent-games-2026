/** Typed build-time config. Every value comes from a VITE_* variable; there are no secrets in the frontend. */
function trimSlash(value: string): string {
  return value.endsWith('/') ? value.slice(0, -1) : value;
}

export const config = {
  apiBase: trimSlash(import.meta.env.VITE_API_BASE || '/api'),
  agentsBase: trimSlash(import.meta.env.VITE_AGENTS_BASE || '/agents'),
  defaultAgent: import.meta.env.VITE_DEFAULT_AGENT || 'blast_radius',
} as const;
