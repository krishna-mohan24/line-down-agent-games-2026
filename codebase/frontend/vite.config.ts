/// <reference types="vitest/config" />
import { fileURLToPath, URL } from 'node:url';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vite';

// Local dev proxies the same relative paths the HTTPS load balancer serves in the cloud,
// so the app never needs CORS or absolute URLs. Docker compose overrides the targets
// (http://backend:8080, http://agents:8081). The proxy streams responses as they arrive,
// so Server-Sent Events from /agents/chat/stream are not buffered.
const apiTarget = process.env.VITE_PROXY_API ?? 'http://localhost:8080';
const agentsTarget = process.env.VITE_PROXY_AGENTS ?? 'http://localhost:8081';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    host: true,
    port: 5173,
    strictPort: true,
    // In Docker on macOS/Windows, file events from the host don't reach the container: poll instead (compose sets it).
    watch: process.env.VITE_USE_POLLING === 'true' ? { usePolling: true, interval: 300 } : undefined,
    proxy: {
      '/api': { target: apiTarget, changeOrigin: true },
      '/agents': { target: agentsTarget, changeOrigin: true },
    },
  },
  preview: {
    port: 4173,
    proxy: {
      '/api': { target: apiTarget, changeOrigin: true },
      '/agents': { target: agentsTarget, changeOrigin: true },
    },
  },
  build: {
    target: 'es2022',
    sourcemap: true,
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
  },
});
