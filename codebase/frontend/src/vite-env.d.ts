/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE?: string;
  readonly VITE_AGENTS_BASE?: string;
  readonly VITE_DEFAULT_AGENT?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
