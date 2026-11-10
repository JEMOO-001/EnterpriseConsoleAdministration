# Portal platform review round1: held-request cleanup and section filter identity

Resume SAME session3a48b18b-4c83-4961-b959-2e9217ac8500, exact Opus5.5 High.
Phase B59393 is TERMINALexit0. Author reports276 backend/18.79s (7-file format,
Ruff clear),235 frontend/617.7ms plus lint/format/types/build, main492.02kB.
Codex reviewed native projection/integration, full new tests, all existing-test/
fixture/runner changes and UI/docs. No native-projection blocker identified.
Independent gates have NOT run. Original Phase B scope/exclusions persist; no
human progression/source gate. Claude authors all changes; Codex reviews only.

## 1. The held request must be released and settled on every exit

test_sign_out_during_held_platform_read_withholds_report_and_snapshot creates
pending, waits for entered and later for pending with five-second timeouts, but
has no finally. An early arrival/signout/assertion failure can leave the peer
held and the task unowned until enclosing shutdown. Those two waits do not prove
bounded release/cleanup. Preserve the real route, signout, no result/no early
snapshot and no further native request assertions.

Use finally to release, cancel pending if needed and bound its settlement; retrieve
the exception of a finished non-cancelled task without raising that exception or
swallowing cancellation of the caller. If asserting settled, do so after finally
on a successful body so the original failure is not masked. Do not use the imported
operations_support.settle here: that waits for worker jobs, not this request task.
One small inline finalizer/local helper is sufficient; no generic framework or
extra test-count padding. A cancellation-resistant task is not killed; document
that asyncio.run shutdown can still wait rather than overclaiming termination.

## 2. Each inventory section should open without another section's local filter

InventoryPage owns useState(search). The sibling routes render the same component
type without an explicit per-section identity; the new /platform route changes
props without expressing that its local filter must be fresh. A filter carried
from Services could hide every platform row, contrary to browse-first behavior.
This is a source-based React identity finding, not a claimed mounted reproduction.

Primary React state contract checked by Codex:
https://react.dev/learn/preserving-and-resetting-state
State belongs to render-tree identity; a stable different component key resets it.
Challenge the finding if current source proves an existing explicit remount fence.
Otherwise give the six rendered InventoryPage elements stable distinct section
keys (services/machines/datastores/gateways/certificates/platform). Put the key on
the PAGE ELEMENT, not merely on Route. That keeps within the already edited App.tsx,
avoids effects tied to fresh categories array literals and prevents resetting input
on ordinary re-renders within one section. Don't remount the session boundary,
change private query keys or cause an automatic native inspection; cached/latest
snapshot reads and explicit Inspect environment must keep their current behavior.

No new React/JSX runner, package, source-string assertion or mirrored formatter is
needed for these small identity props. Source review, existing235 frontend tests,
types/lint/format/build are appropriate; mounted/navigation/keyboard/layout proof
stays pending because browser/server starts are restricted.

## 3. Tighten the related documentation

Update feature doc and appended platform Security-Checks section to actual bounded
cleanup and per-section filter reset, with the honest unmounted/cancellation limits.
The inventory acceptance opening still says five UI sections; there are now six.
Clarify that the two NEW platform reads add no POST/control; existing inventory
still performs its separately governed federated server-token exchange where
needed. Don't suggest the whole inventory inspection makes no POST at all.
The Projection docstring mentions an admitted-row count whose unused field you
already removed; align that docstring if editing it is justified, without adding
replacement state/abstraction. DESIGN can remain unchanged if no applicable
inventory behavior section exists; don't invent a claim that style tokens changed.

Allowed rework paths: backend/tests/test_inventory_platform.py;
frontend/src/App.tsx; feature docs/portal-platform-observations.md,
docs/inventory-acceptance.md and appended platform section of Security-Checks.md;
platform.py docstring only if needed. No existing-test/fixture/runner change needed.
Keep the accepted native behavior and all previous assertions. Report any design
disagreement with evidence rather than blindly following the proposed solution.

Through lean-ctx CLI, run python scripts/backend.py check --slice inventory and
frontend npm test, npm run lint, npm run format:check, npm run build. Freeze all
affected code/tests/runner after gates for independent checks. No full backend or
overlapping gates. Report exact changes, existing-test effects, test counts/timings/
warnings and pending acceptance, directly through owned stdout.

Never read .runtime artifacts or bypass the rejected log-read path; no real.env,
secret/credential/license/customer/runtime/database/log/browser/session/profile/
auth/ignored/outside-workspace data or test_config.py. No nested agent/CLI,
stage/commit, real Portal/host/registry/SQL connection or mutation, deployment,
host/security/service changes, browser/server/fixture start, notification or
API-key/paid/reset/credit/model fallback. Prior approved source boundary persists.
