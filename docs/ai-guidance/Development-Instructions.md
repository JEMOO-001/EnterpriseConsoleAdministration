# Development Instructions

These instructions apply to all Enterprise Console code. Read this file and
`Security-Checks.md` before implementation and review.

## Product and stack

- Build a custom administration console for the entire ArcGIS Enterprise 11.4
  environment, including mixed application types and their dependencies.
- Backend: Python and FastAPI. Frontend: React, TypeScript, and Vite.
- Target operating system: Windows. Target Portal: `https://portal.example.com/portal`.
- Deliver usable increments. Keep the full product scope in the specification;
  identify the functionality that is actually implemented in each increment.

## Organization from the beginning

- Organize code by feature and responsibility, with explicit public contracts.
- Keep API routes, business rules, external clients, data access, schemas, and UI
  components separate. Routes and pages orchestrate; they do not own everything.
- Every module, class, function, hook, and component has one clear responsibility.
- Keep the application entry points small. Never accumulate feature logic in
  `main.py`, `App.tsx`, a global service, or a catch-all utility module.
- Prefer descriptive names and explicit dependencies over hidden global state.
- Extract a smaller component when a section has its own responsibility, state,
  interaction, or reusable presentation. Avoid arbitrary line-count rules and
  extracting one-use wrappers that add no meaning.
- Shared code belongs in shared modules only after there is a real shared need.
  Do not duplicate business rules between the frontend and backend.

## Object-oriented backend

- Use cohesive classes for external clients, domain services, repositories, and
  stateful collaborators. Inject their dependencies through constructors.
- Separate domain decisions from HTTP, storage, scheduling, and serialization.
- Prefer composition to inheritance. Introduce an interface or protocol when an
  actual boundary requires interchangeable implementations or focused testing.
- Keep state private to its owner and expose small, typed operations.
- Avoid deep inheritance trees, speculative base classes, generic repository
  frameworks, and classes that merely wrap a single stateless helper.
- Use typed functions for simple transformations and Pydantic models for API
  contracts; OOP does not require turning every function into a class.

## React and frontend boundaries

- Use idiomatic functional React components and custom hooks. Backend OOP does
  not require React class components.
- Keep feature pages, feature components, hooks, API clients, and types separate.
- Presentation components receive typed props. Hooks own fetching and lifecycle.
  External requests go through a dedicated API module.
- Split substantial components into smaller components with meaningful names.
  Avoid components defined inside other components and redundant state.
- Handle loading, empty, error, unavailable, and success states explicitly.
- Preserve keyboard access, visible focus, readable contrast, and responsive
  layouts. Use semantic HTML before adding ARIA.
- Never display invented live statistics or mark unimplemented functionality as
  operational. Clearly distinguish observed results from inferred conclusions.

## ArcGIS integration and security

- Use documented APIs and verify operations against 11.4. Keep ArcGIS credentials
  on the backend; never include them in browser configuration or responses.
- Use a shared external-client boundary for timeouts, TLS, error parsing, and
  concurrency limits. HTTP 200 does not imply success: inspect ArcGIS error bodies.
- Preserve Unknown when checks cannot establish component health. A successful
  admin request does not establish access for another user.
- Mutating operations require authorization, preview/impact analysis, an audit
  record, and a snapshot where recovery is supported. Do not promise rollback for
  operations that cannot be reversed.
- Do not edit Portal installation files or databases directly to imitate the UI.
- Keep long-running work in workers with durable progress when implemented.
- Apply relevant checks in `Security-Checks.md` and record inspected evidence;
  never mark unverified checks as passed.

## Verification and delivery

- Keep dependency versions reproducible and secrets out of source control.
- Test domain behavior and external failure cases at the responsible boundary.
  Prefer meaningful integration checks over tests that repeat implementation.
- Run backend checks, frontend type checking, linting, and a production build for
  the features changed. Inspect the running UI when UI behavior changes.
- Keep startup instructions and environment examples current.
- Report what works, how it was checked, and remaining requirements honestly.
