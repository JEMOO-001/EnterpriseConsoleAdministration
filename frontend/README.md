# Enterprise Console frontend

React + TypeScript + Vite. See the [project README](../README.md) for setup and scope.

Run `npm ci`, then `npm run dev`. The backend must be running on localhost:8000.
The development server listens on http://127.0.0.1:5173 and proxies `/api`.

Checks: `npm run lint`, `npm run format:check`, and `npm run build`.

Pages, feature components, query hooks, API contracts, and layout are separated
under `src`. Planned sections contain no live data or administration actions.
