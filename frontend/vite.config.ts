import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
// CONSOLE_LISTEN_LAN=true in the project's root .env (or the environment) is the
// same switch the backend reads, so one line opens both servers to the local network.
const lanSetting = (mode: string): boolean => {
  const value = loadEnv(mode, '..', 'CONSOLE_').CONSOLE_LISTEN_LAN ?? ''
  return ['1', 'true', 'yes', 'on'].includes(value.trim().toLowerCase())
}

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  server: {
    // This machine only by default. CONSOLE_LISTEN_LAN=true or `npm run dev:lan`
    // also listens on the local network, so http://<LAN-IP>:5173 works too. /api
    // is proxied server-side to the backend, so the page and the API stay
    // same-origin on either address.
    host: lanSetting(mode) ? '0.0.0.0' : '127.0.0.1',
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
}))
