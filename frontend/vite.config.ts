import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
export default defineConfig({
  plugins: [react()],
  server: {
    // Listen on all interfaces: localhost and this machine's local network.
    // The browser opens http://127.0.0.1:5173 or http://<LAN-IP>:5173, and
    // /api is proxied server-side to the backend, so the page and the API
    // stay same-origin on both addresses.
    host: true,
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: process.env.CONSOLE_API_TARGET ?? 'http://127.0.0.1:8000', ws: true },
    },
    headers: {
      'X-Content-Type-Options': 'nosniff',
      'X-Frame-Options': 'DENY',
      'Referrer-Policy': 'strict-origin-when-cross-origin',
      // Dev only: Vite's HMR needs inline scripts (React refresh preamble) and
      // injected <style> tags, so script/style allow 'unsafe-inline' here. The
      // production backend serves the strict policy without it.
      'Content-Security-Policy':
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self'; font-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
    },
  },
})
