import { defineConfig } from 'vitest/config';
import { loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const apiOrigin = env.SOPHIE_API_ORIGIN || 'http://127.0.0.1:8020';
  return {
    plugins: [react()],
    build: {
      rollupOptions: {
        output: {
          manualChunks(id) {
            if (id.includes('/node_modules/.pnpm/livekit-client') || id.includes('/node_modules/livekit-client')) return 'livekit';
          },
        },
      },
    },
    server: {
      host: '127.0.0.1',
      port: 3020,
      proxy: {
        '/agi': apiOrigin,
        '/sophie': apiOrigin,
        '/api/auth': apiOrigin,
      },
    },
    test: {
      environment: 'jsdom',
      setupFiles: './src/test/setup.ts',
      environmentOptions: {
        jsdom: { url: 'http://127.0.0.1:3020/' },
      },
    },
  };
});
