# Resolve the independent Data Store review findings

Resume SAME325e265e-ed40-463b-a6ca-86e6e06e8d5b, exact Opus5.5 High, NORMAL WRITER
profile (no --read-only). Human-approved remaining-work source boundary applies;
Claude implements, Codex reviews and independently verifies. No competing writer.
The previous read-only report is received through owned79047 TERMINAL0. Its source
review was partial, with no gates: do not call the whole feature independently accepted.

Read-only scope/exclusions remain in claude-datastore-final-review-brief.md, expanded
ONLY for the necessary logging authority correction below. No protected test_config.py,
.runtime/.git/ignored/auth/browser/session/runtime/customer/native data; no live
connections/mutations, server/browser/fixture startup, native calls, package install,
staging/commit, external agent or usage/billing/reset/API/model fallback. Use only
approved fixed project runners, synthetic HTTP and isolated storage. Do not run
the full product suite yet. Do not remove/relax existing regression tests.

Codex inspected the cited current source and accepts the following corrections:

1. P2 navigation: open() must not abort an in-flight apply or clear its consumed
consent/uncertainty. Prefer deferring the latest requested saved reference (including
blank/invalid/current IDs) until apply finishes. Dispose/account change still aborts
private work and drops state. Ensure rapid URL changes back to the current ID cancel
an older deferred selection. No second native apply; preserve a visible ongoing
warning. Test real deferred promises/signals, latest navigation and final selection.
Do not rely solely on disabling visible links: browser Back/Forward still invokes open.

2. P3 history: keep the intentional ability to load private options/history during
apply without aborting apply. After apply, await an earlier in-flight load and issue
a FRESH history hydration (unless disposed). A load issued before claim may not know
the new run. Disable load-error Try again while busy as well. Test stale history then
a second fresh response, not source-string or implementation-call-count mirroring.

3. P3 projection: for non-tile kinds, missing own machines/nodes carrier always
withholds association even when unrelated unavailableMachines exists. Parse all
carriers for contradictions as before. Tile-cache documented unavailable list behavior
stays. Add four-kind missing-carrier regressions and preserve complete false facts refusal.

4. P3 retention: canonicalize ONLY DataValidationStore.prune()'s supplied Portal
using TrustedTarget(...).base_url, matching row ownership. Do not change the shared
Actor/worker identity or other repositories' established keys. Test expired rows
with explicit:443 and canonical IPv6 forms plus another Portal's preserved rows,
isolated storage only. No native/provider connection.

5. P3 cause wording: fence_refused means the final pre-send fence DID NOT PASS
(refused OR interrupted), not necessarily that a check ran and failed. Use accurate
UI/doc wording without a schema expansion or fabricated cause. Preserve the strong
fact that the Console did not open the request. Add meaningful cancellation-before-
fence regression if current coverage lacks it, not an exact label-copy test.

6. P3 refusal UI: when a refusal has a native in-body code, show that code alongside
HTTP status distinctly (e.g. ArcGIS403, HTTP200). Keep safe fixed numeric fields only.

7. CLOCK finding is NOT an established product defect: the docs already explicitly
allow a claim/intent to remain unresolved on clock reversal (lines125-128). Codex
chooses the existing conservative behavior, NO automatic second settlement/retry.
Clarify that a rewind between observation and storage can leave intent unresolved;
add a focused regression for observedT0+5/settleT0+2 preserving no facts/intent. If
existing coverage already proves it, identify it rather than duplicating it.

8. Authority question now RESOLVED from official Esri User reference:
https://developers.arcgis.com/rest/users-groups-and-items/user/
role=org_admin also includes custom administrative roles; roleId is the optional
custom-role identifier. Current default-admin-only policy must reject nonempty
roleId and malformed roleId values (absent/null/empty are the bounded accepted
default-role representations). Keep exact username, disabledFalse and orgId checks.
Harden BOTH data_validation_authority.py and the same boundary in
backend/app/monitoring/log_debug_native_authority.py; this is a necessary correction
to the already-accepted temporary-logging gate, not a broad role-system redesign.
Do not confuse roleId with provider='enterprise' (an enterprise identity can have
the default role). Two simple local checks are fine; avoid speculative frameworks.
Prove fresh custom role refuses before native dispatch for preview/apply and logging,
malformed values refuse, ordinary default fixtures still pass, and role changes
between preview and apply cannot send. Use task-necessary synthetic helpers only.

Concrete edit/read manifest: original final-review manifest plus
backend/app/monitoring/log_debug_native_authority.py;
backend/tests/test_log_debug_native_authority.py and its imported synthetic
test_log_debug_storage.py/test_monitoring_log_settings.py/test_monitoring_sources.py
helpers; the relevant log-debug-native-authority runner slice in scripts/backend.py.
Feature docs data-store-validation.md and temporary-logging-settings.md (or existing
same-tree logging feature doc), security execution report only. Codex owns controller/
review/continuation records; do not update them. No real .env or .env.example needed.

Finish these bounded corrections, run data-validation and log-debug-native-authority
fixed backend slices, frontend tests/lint/format/types/build. Correct formatter issues
only within your exact changed paths; no broad formatting. Freeze source/tests/runner
after author gates. Return COMPLETE concise stdout with each issue disposition,
exact edits and actual gate results, existing-test changes, limits and remaining
native/mounted/full-product proof. Do not spend the entire turn cap exploring; return
progress before the cap if incomplete. No next-step or source approval is required.
