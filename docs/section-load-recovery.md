# Section loading and rendering recovery

Implemented by authorized Codex ordinary fallback2026-10-22 while Claude was
actually limited until11:10Africa/Cairo (08:10UTC). Local quality/build proof and
independent source/mounted acceptance are recorded below; this is only one
deployment-readiness capability, not a production-readiness verdict.

ConsoleLayout now places an error boundary around its routed main content,
including the existing lazy sections and their Suspense boundaries. If a lazy
module fails or routed content throws while rendering, the section shows fixed
recovery text while the sidebar, account/environment header and footer stay
mounted. It does not infer a network, stale-cache or authentication cause.

The operator can open another section or explicitly reload the console. No timer,
automatic reload, dynamic-import retry loop, API retry, native dispatch or action
replay is introduced. A pathname/query change clears a prior failure flag before
rendering the new route. The boundary is NOT React-keyed by the URL: healthy
children keep their existing reconciliation identity and filter/state lifecycle.
React's rejected lazy-module promise still requires a full
explicit reload to retry that module. The reload notice explains that a request
already sent may have committed and its saved status must be checked first.

The boundary records a boolean failure flag and the transient route reset value;
it does not display or serialize
the exception, stack, credential or private child evidence. The existing route
pathname/query is only a transient reset value, never a rendered value or new
storage/telemetry record. Caught section errors use React's default caught-error
reporting; this feature adds no telemetry, logging or custom error handler.
Recovery text and destinations are fixed. Existing semantic buttons/links and design
classes are reused; no tokens, assets, dependencies or framework were added.
React's built-in error-boundary API requires the small internal class; the
route-scope wrapper remains functional.

Manual review corrected an initial keyed-wrapper approach before acceptance:
keying the wrapper on every query change would remount healthy pages and could
discard local action state. The final wrapper keeps its identity; pure derived
state clears only its recorded failure when the route value changes. No command
or mutation is triggered by that state transition.

This boundary does not catch event-handler errors, arbitrary async callbacks,
HTTP error responses, errors in the persistent shell or errors in the fallback
itself. Existing request/session/action recovery continues to handle those cases.
It does not replace backend authorization or saved unknown-outcome handling.

Local verification: existing303frontend regression tests pass in951.3015ms;
lint, formatting, TypeScript and production build pass. Main496.28kB,
DependenciesPage5.92kB/reverse20.02kB, no bundle warning. The earlier938.967ms run
and496.14kB build preceded the healthy-child identity correction and are historical.
The complete changed source/diff was manually reviewed by Codex. Backend source
was unchanged and its settled370/63.06s scoped proof was not needlessly rerun.

These tests do NOT mount or prove the new boundary's runtime recovery. No tests
are added merely to repeat the boolean state or fixed
copy. The installed Node test runner cannot mount TSX; no test framework is added
or browser/server started to work around the saved restrictions. Mounted lazy-
chunk failure, render-error, keyboard/focus and in-flight-action recovery acceptance
remain pending. No backend changes.

Post-reset independent source review (Claude Opus 5.5, read-only, 2026-10-23) found
no demonstrated code blocker in the boundary, its main-content placement, the
unkeyed reset value or the fixed recovery actions. It read source and guidance only;
it ran no commands, tests, build, browser or mounted check, so it proves no runtime
recovery. Its source reasoning that a reset value change and a child render error
in the same render still show the fallback depends on React reconciliation detail
and needs the mounted check below. Live/native and deployment scope remain pending.

Required mounted acceptance when authorized:
- Reject a lazy module import and throw a child render error: the fixed fallback
  appears, navigation/header remain usable, raw error data is absent from the UI.
- From a healthy section, navigate to a route whose child throws synchronously on
  its first render after the pathname/query reset value changes: the fixed fallback
  appears in that same navigation and the error does not escape to the root.
- Change a filter on a healthy page: local input/confirmation state and an
  in-flight action retain their existing lifecycle; no wrapper-key remount.
- Navigate away from a failed section and back; exercise explicit full reload
  after a failed lazy import, without loops or any repeated action POST.
- Interrupt a synthetic governed action, reload explicitly and check saved status
  before any new action; verify keyboard/focus/mobile navigation recovery.

References: [React Component lifecycle and error boundaries](https://react.dev/reference/react/Component);
[createRoot caught/uncaught error handlers](https://react.dev/reference/react-dom/client/createRoot).
