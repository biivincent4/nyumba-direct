import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The Django API runs on :8000; the dev server proxies to it so no CORS setup is needed.
const API = process.env.API_URL ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: API, changeOrigin: false },
      '/media': { target: API, changeOrigin: false },
    },
  },
})
