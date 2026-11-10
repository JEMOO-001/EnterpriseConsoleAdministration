# Codex restart-indicator review: bounded cleanup and inspectable saved evidence

Resume SAME Claude session620bd830-4190-4db8-b69b-eaaa905e2368, exact
claude-opus-5-5 High. Resumed Phase B81964 is terminal exit0; author935 backend/
92.70s and234 frontend gates pass. The source boundary is already approved; no
human progression/source question. Claude authors all code/tests/feature docs;
Codex guides/reviews/verifies only. No stage/commit; preserve older staged work.

Codex reviewed every backend production delta/new module, both new backend tests,
existing-test default-False helper changes, all frontend contracts/components and
the new frontend tests. Native/reader/DTO/frontend code matches the reviewed source.
The native boundary and closed contracts have no identified production blocker.
Independent checks are pending. Apply the narrow corrections below; challenge any
assumption with concrete evidence. Original Phase B requirements/exclusions persist.

## 1. Two finalizers are not bounded

In backend/tests/test_host_restart_indicators.py:
- test_session_ending_during_restart_read_withholds_the_indicators, finally around369;
- test_sign_out_during_selected_hour_read_withholds_the_indicators, finally around594.

Both release/cancel, then await asyncio.gather(..., return_exceptions=True) with no
timeout. The earlier arrival/response timeouts do not bound these finalizers. Your
closing claim that every settle wait is bounded is therefore inaccurate. Keep the
actual held production route, signout/authority and no-leak assertions. Add bounded
settlement/cleanup in finally, retrieve any finished task exception safely, and
avoid swallowing cancellation indefinitely or masking the original test failure.
No new generic test framework or test-count padding. Record the actual remaining
limitations rather than claiming arbitrary cancellation-resistant tasks are killed.

## 2. Historical evidence must identify its indicators

RestartIndicatorCaptureLine currently shows only observed/not_observed/unknown
counts. Two captures with different affected indicators can display exactly the
same summary; the user cannot see which named check/reason applied at that historical
time. Looking at a current live read would answer a different question.

Keep the compact summary if useful, but make the SAME capture's three fixed names,
states and fixed unknown reasons inspectable. Prefer a small semantic details/
summary disclosure with existing labels/state text and a shared list if justified
by live/capture reuse. No new API/native request, CSS, package or arbitrary IDs;
do not substitute current evidence for historical evidence. Keep unreported distinct
from not_observed and the fixed presence-only/non-atomic interpretation. No reboot
control or health verdict. Preserve the source/sample time labels around the capture.

Use meaningful existing parser/contract tests and source/type/build verification;
do not add source-string assertions, an implementation-mirroring formatter just for
tests, a new JSX runner, mounted browser/server startup or dependency installs.
Mounted/keyboard/responsive acceptance stays pending because those actions are
restricted. Update DESIGN and feature/capture guidance to the actual small UI.

## 3. Test count explanation and documentation precision

Your source count80 agent+43 Console is off by one: Codex's enumeration of the
parameterized test cases gives81 agent+43 Console =124, consistent with811+124=935.
Confirm/correct that explanation; don't change tests just to force a count. The
native support/signatures/NULL queries/closed states remain accepted. Review any
claims of bounded cleanup or capture details in the new feature/security docs so
they match the final implementation. Keep independent proof pending until Codex runs
it. No real/native/proxy/mounted or full-product acceptance claim.

## Gates, output and restrictions

Through installed lean-ctx CLI, scoped format if needed then:
python scripts/backend.py check --slice host-restart
Frontend npm test, npm run lint, npm run format:check, npm run build.
No full backend run or overlapping independent checks. All native peers synthetic,
storage isolated. Do not weaken existing assertions/defaults, edit controller
records, stage/commit or touch unrelated source.

Never read real .env/secrets/credentials/license/runtime/customer/database/log/
browser/session data, ignored/profile/auth/outside-workspace trees or test_config.py.
The new run's .runtime artifact read was rejected by automatic review: neither actor
may inspect those files via another tool or workaround. Return a COMPLETE closing
report directly through this authorized process output, which Codex will read.
No live registry/host/Portal/SQL reads or mutations, deployment, host/security/service
changes, browser/server/fixture startup, notifications, nested agents/CLI, direct
.venv/python-c/Node-e/Ruff workaround or API-key/paid/reset/credit/model fallback.

Report exact edited paths and existing-test changes; the actual fixes/tradeoffs;
counts/timings/warnings from all gates; any disputed finding; pending native/mounted
proof. Freeze code/tests after gates for independent verification.
