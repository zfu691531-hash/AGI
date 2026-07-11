import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 3020,
    proxy: {
      '/agi': 'http://127.0.0.1:8020',
      '/sophie': 'http://127.0.0.1:8020',
      '/api/auth': 'http://127.0.0.1:8020',
    },
  },
});
