import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss()],
  esbuild: mode === 'production'
    ? {
        // Strip debug logging from production bundles; keep console.warn/error
        pure: ['console.log', 'console.debug', 'console.info'],
        drop: ['debugger'],
      }
    : undefined,
  build: {
    sourcemap: false,
    rollupOptions: {
      output: {
        // Split large, rarely-changing vendor code into separately cached chunks
        manualChunks: {
          react: ['react', 'react-dom', 'react-router-dom'],
          charts: ['recharts'],
          query: ['@tanstack/react-query', 'axios'],

        },
      },
    },
  },
}))
