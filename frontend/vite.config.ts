import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The bridge server (api/server.py) runs on :8000 and talks to the real
// Oscilon CLI. The dev server proxies /api so the browser never needs CORS.
//
// VITE_API_PROXY_TARGET lets docker-compose point this at the `backend`
// service's container DNS name. On the host, Compose exposes the backend
// on port 8001.
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    proxy: {
      '/api': {
        target: process.env.VITE_API_PROXY_TARGET ?? 'http://127.0.0.1:8001',
        changeOrigin: true,
      },
    },
  },
});
