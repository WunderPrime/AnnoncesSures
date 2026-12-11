import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Le front appelle /api/... ; Vite redirige vers l'API FastAPI (pas de souci de CORS).
// ws: true -> le WebSocket du modérateur passe aussi par le proxy.
export default defineConfig({
  plugins: [react()],
  build: { chunkSizeWarningLimit: 1000 },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: process.env.API_URL || 'http://localhost:8000',
        changeOrigin: true,
        ws: true,
        rewrite: (p) => p.replace(/^\/api/, ''),
      },
    },
  },
})
