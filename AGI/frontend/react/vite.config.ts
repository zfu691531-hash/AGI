import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 3020,
    proxy: {
      '/agi': 'http://127.0.0.1:8020',
      '/sophie': 'http://127.0.0.1:8020',
      '/api/auth': 'http://127.0.0.1:8020',
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: './src/test/setup.ts',
    environmentOptions: {
      jsdom: { url: 'http://127.0.0.1:3020/' },
    },
  },
});
