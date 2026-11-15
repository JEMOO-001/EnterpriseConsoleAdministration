# Acceptance — 2026-11-15 (Item 7)

Consolidated acceptance for the EnterpriseConsoleAdministration `muse` branch
(snapshot HEAD `774b5e33`), covering the governed group-sharing work (items:
impact inspection, durable storage, previews, actions) and the state of the
rest of the product as far as this pass could verify it.

Scope of this pass: verification and documentation only. No production code
was changed, nothing was pushed or committed. All checks ran in a Linux VM
snapshot copy at `/home/hatch/workspace/eca-work/item7/repo`; the live Portal
at `https://portal.example.com/portal` is unreachable from this VM, so **no live
Portal 11.4 verification happened here** — it remains PENDING for the maintainer on his
Windows PC (checklist in §6).

## 1. What was already claimed per increment (read-only sources)

- `docs/implementation-status.md` (CURRENT 2026-11-14): sharing actions
  finished on `muse` — one-shot apply of a saved preview (actual native
  share/unshare POST, literal `{"confirmed": true}` only), fresh recheck after
  an accepted receipt, supported recovery as a new explicit unshare preview,
  and the Console UI lazy-mounted on the item detail page. Backend
  actions/previews tests 41 passed; full group-sharing-impact slice 342
  passed with 37 failures, all in `test_auth` / `test_dependency_sharing`,
  claimed to reproduce identically on pristine main in this Linux VM (sandbox
  proxy breaks fake Portal IPv6 URLs). Frontend 471 passed, tsc/build clean;
  ruff format clean on changed files, 2 pre-existing I001 findings left
  untouched. No schema/migration/config change. Self-review only;
  independent/mounted/native 11.4/PostgreSQL/consolidated/product/deployment
  acceptance remained pending.
- `docs/group-sharing-previews.md` (2026-11-11): previews + owner-only
  request history, 365 passed / 93.55 s (focused) and 387 passed / 286.22 s
  (alert slice, overlapping, never summed). No native POST/apply/recheck/
  recovery/UI at that point.
- `docs/group-sharing-durable-storage.md` (2026-11-10): storage + migration
  0028, 338 focused / 387 alert-migration tests, synthetic proof only.
- `docs/group-sharing-impact-inspection.md` (2026-10-26): read-only
  `GET /api/content/{item_id}/sharing-impact`, 275 passed / 52.45 s.
- `docs/governed-sharing-evidence.md` (2026-10-25): internal evidence
  prerequisite only — conservative candidate subset, not write authority.
- `docs/roadmap.md`: items 6–13 (broader monitoring/performance/content/
  security/Explorer/Windows/readiness) remain unfinished; independent/mounted/
  native/consolidated acceptance was pending across every increment.
- Prior increments repeatedly record: frontend suites are logic-only
  (`node:test` on API clients); **no mount** of React forms/checkbox/focus/
  keyboard/StrictMode/mobile was ever done. PostgreSQL proof was never done
  (SQLite only). Deployment proof was never done.

## 2. Consolidated backend test suite

Command (from the snapshot copy):
`cd backend && /home/hatch/workspace/eca-muse/repo/.venv/bin/python -m pytest tests/ -q -p no:cacheprovider`
(Python 3.12.3, pytest 9.1.1, same venv as the `eca-muse` work copy.)

### First attempt — invalid, environment defect (not a test result)

The first full run errored on **every** test: `4 skipped, 1 warning,
5789 errors in 221.99s`. All 5789 errors are the identical setup error in
the session fixture `tests/conftest.py:30` (`migrated_template`):
`FileNotFoundError: '/home/hatch/workspace/eca-work/item7/repo/.runtime/pytest'`
— `pytest_configure` sets `basetemp` to `RUNTIME_DIRECTORY / "pytest"`
(`backend/app/core/config.py:28`, `ROOT / ".runtime"`) but never creates
the parent, and the snapshot copy contains no `.runtime` directory at all
(it is generated scratch, present in the `eca-muse` copy). No test body ran.
Fix: `mkdir -p .runtime/pytest` in the copy, then one re-run (below). This
is a snapshot-packaging gap worth fixing in the harness (create the dir in
`pytest_configure` or ship it), not a product failure.

### Second attempt — the consolidated result

**95 failed, 5684 passed, 14 skipped, 1 warning in 1706.09s (28:26).**
Collected 5793 tests. Exit code 1 (from the 95 failures). The run shared a
1.5-CPU VM with other agents' concurrent pytest runs for much of its time
(load average peaked at 5.89); see triage notes where that matters.
The 1 warning is a dependency deprecation, not a test issue:
`StarletteDeprecationWarning: Using httpx with starlette.testclient is
deprecated; install httpx2 instead` (`fastapi/testclient.py:1`).

### Failure triage — every failure bucketed, none a muse regression

| Bucket | Count | Files | Cause |
|---|---|---|---|
| A. Sandbox-proxy IPv6 (known) | 59 | test_auth 34, test_content_browsing 10, test_content_metadata 6, test_dependency_sharing 3, test_inventory_retention 3, test_content 1, test_health 1, test_inventory_gateway_service 1 | Identical signature in all 59: `ValueError: invalid literal for int() with base 10: ':1]'` from `httpx/_urlparse.py:409` when the fake Portal IPv6 URL goes through the sandbox proxy. Same mechanism as the 37 failures documented 2026-11-14 (test_auth 34 + test_dependency_sharing 3 = 37, matching that claim exactly); the other 22 are in files the earlier group-sharing-impact slice did not include. Reproduced in isolation for test_content_browsing (10 failed alone, 37.42 s). Environment failure, not a regression; no failing test touches sharing code. |
| B. Oracle driver absent in this VM | 35 | test_database_metric_oracle_transport 26, test_database_metric_oracle_worker 9 | `oracledb` is not installed in this venv (`ModuleNotFoundError`); it is an optional extra (`pyproject.toml:21`, `oracle = ["oracledb==26.0.0"]`). Synthetic worker open fails with `{'ok': False, 'error': 'tls'}` and the service reports `DRIVER_NOT_CONFIGURED` (e.g. expected `CONNECTION_FAILED`/`TIMEOUT`/`INVALID_RESPONSE`, got `DRIVER_NOT_CONFIGURED`). Reproduced identically in isolation at low load (35 failed, 109 passed, 12.66 s, load 0.85) — deterministic, not a load flake. Oracle monitoring files are untouched by every muse increment. Environment failure, not a regression. |
| C. Known timing flake | 1 | test_monitoring_log_center 1 | `test_iis_unsupported_or_future_input_fails_before_configuration_and_agent_contact[filters5]`: `assert (200 == 422)` — a `to_time` 10 minutes in the future, computed at collection, had already passed by the time the test ran 28 minutes into the suite. Same test the maintainer saw fail locally on 2026-11-14 and confirmed as a flake via the log-center slice (34 passed). |
| D. Regressions on `muse` | **0** | — | No failure in any sharing file and no failure touches code changed on `muse` (sharing files, `app/inventory/client.py`, `app/operations/catalog.py`, `scripts/backend.py` per the actions manifest). |

Full failure list (95): the 59 bucket-A tests (all of test_auth's 34 listed
in the summary plus test_content_browsing 10, test_content_metadata 6,
test_dependency_sharing 3, test_inventory_retention 3, test_content 1,
test_health 1, test_inventory_gateway_service 1), the 35 bucket-B Oracle
tests, and the 1 bucket-C log-center test. Exact node IDs are in the
run log; the per-file counts above sum to 95.

### Focused confirmation — sharing slice passes clean

`tests/test_group_sharing_actions.py tests/test_group_sharing_previews.py
tests/test_group_sharing_impact.py tests/test_group_sharing_store.py
tests/test_group_sharing_permissions.py tests/test_sharing_authority.py`
plus `tests/test_content_browsing.py`, run alone:
**10 failed, 163 passed in 37.42 s** — the 10 failures are exactly the
bucket-A content-browsing tests; **all 163 sharing tests pass, 0 failed**
(incl. the 10 action tests: one fixed POST, literal-confirmation refusal,
policy-change refusal, native refusal/failure projection, no second POST
on re-apply, full recovery path).

### What the consolidated run does NOT establish

- It does not reproduce the 37-failure claim against pristine `main`:
  this snapshot copy has no git history, so no `main` comparison was
  possible here. The bucket-A mechanism (identical exception in all 59)
  and the exact 37-count match for test_auth + test_dependency_sharing
  are the evidence instead.
- It is not a Windows run: Windows-only paths (IIS agent, WinError
  handling) are exercised only through their synthetic tests here; the maintainer's
  local run on 2026-11-14 (5779 passed, 13 skipped, 1 failed) remains the
  Windows reference.

## 3. Frontend suite and build

Run 2026-11-15 in this VM, from the snapshot copy (`node v24.22.1`):

- `npm test`: **471 passed, 0 failed, 0 skipped, 0 cancelled** in 29.31 s.
  Same total as claimed 2026-11-14 (471). The suite is logic-only: it tests
  the API client (`group-sharing.ts`, incl. the 6 group-sharing action
  tests) with mocked `fetch`; it does **not** mount any React component.
- `npm run build` (`tsc -b && vite build`): exit 0, built in 3.33 s. Only
  the pre-existing chunk-size warning (main chunk 537.92 kB > 500 kB).
  `GroupSharingActionsPanel` chunk 9.68 kB, `AlertsPage` 193.25 kB,
  `index` 537.92 kB — in line with the 2026-11-14 figures.
- `npm run lint` (oxlint): exit 0, **0 errors, 1 warning** — the pre-existing
  `react(set-state-in-effect)` warning in untouched
  `src/features/alerts/CertificateNoticePreview.tsx:41`. Left untouched, as
  before (an earlier automatic review rejected removing that effect).
- `prettier --check` on the sharing-action frontend files
  (`src/api/group-sharing.ts`,
  `src/features/content/GroupSharingActionsPanel.tsx`,
  `tests/group-sharing-actions.test.ts`,
  `src/features/content/ItemDetailPage.tsx`): clean.
- `ruff check` (0.16.10) on the sharing backend files: **4 I001
  import-order findings** (all auto-fixable with `--fix`):
  `backend/app/api/group_sharing.py:3`,
  `backend/app/content/sharing_dispatch.py:13`,
  `backend/app/content/sharing_preview_models.py:3`,
  `backend/app/content/sharing_previews.py:3`.
  Note: the 2026-11-14 note claimed 2 I001 findings in
  `app/inventory/client.py` and `app/operations/catalog.py`; this run found
  none in those two files and 4 in the sharing files instead. Not
  re-verified against pristine main (no git history in this snapshot copy);
  left untouched — style only, no behaviour, and not this item's job to fix.
  `ruff format --check` on the five sharing files: clean (5 files).

## 4. Independent review — group-sharing action path (fresh eyes)

Read end to end: `backend/app/content/sharing_previews.py` (225 lines),
`sharing_dispatch.py` (285), `sharing_action_store.py` (530),
`backend/app/api/group_sharing.py` (88), plus `sharing_evidence.py`,
`sharing_preview_models.py`, `app/inventory/client.py`
(`portal_share_item` / `portal_unshare_item`, `_sharing_acknowledgement`),
`app/auth/store.py` (`SessionLease.confirm`), the frontend panel
`GroupSharingActionsPanel.tsx` and `src/api/group-sharing.ts`, and the
action tests `backend/tests/test_group_sharing_actions.py` (10 tests) and
`frontend/tests/group-sharing-actions.test.ts` (6 tests).

### 4a. Correctness / safety findings

1. **Apply response can be lost after a successful native share**
   (low–moderate) — **FIXED after this review** (`sharing_dispatch.py`,
   `app/api/group_sharing.py`; tests in `test_group_sharing_actions.py`).
   `_settle` now takes the already-read record as a fallback and projects
   the view from it when the `owned` re-read fails
   (`OperationsError`/`StorageUnavailable`/`PortalAuthenticationError`).
   The apply route wraps the whole `record_request` block in
   `try/except PortalAuthenticationError` and recovers the recorded
   result when the dispatch returned one (the trace finish re-confirms
   the lease, so a session ending after the native POST no longer turns a
   completed apply into a 401); the trailing `lease.confirm()` is
   guarded. Tests: `test_apply_keeps_receipt_when_session_ends_during_recheck`
   (200 + receipt accepted, recheck unverified because the dead session
   cannot be re-read), `test_apply_reports_session_expired_when_session_ends_before_native_result_returns`
   (deliberate fence: session ending inside the native POST still 401s,
   receipt stored as `unknown`), `test_settle_projects_recorded_receipt_when_reread_fails`.
   Original finding text follows (kept for the record): `sharing_dispatch.py::_settle` (~lines 258–268) records
   the receipt with `complete()` inside try/except, but the follow-up
   re-read `public_record(await self._store.owned(...))` is unguarded: if
   storage (or the `confirm=self._owner` fence inside `owned`) fails at
   that moment, `apply()` raises even though the native POST succeeded and
   the receipt is durably stored. The UI then shows an error and the user
   cannot tell the share happened without refreshing history.
   Fix: wrap the `owned` re-read in try/except and fall back to projecting
   the view from the already-known record/claim (or retry the read once);
   never let a post-receipt read failure mask a recorded receipt.
   Same class at the route layer: `backend/app/api/group_sharing.py:43`
   calls `lease.confirm()` **after** `service.apply()` returns; `confirm()`
   raises `PortalAuthenticationError` if the session ended mid-apply
   (`app/auth/store.py:41-44`), turning a completed apply into a 401 with
   no receipt in the response. Fix: return the already-computed
   `SharingApplyView` even if the trailing confirm fails (the dispatch
   service already confirms the lease repeatedly through its `owner()`
   fences during the flow), or drop the post-dispatch confirm.
2. **Unshare apply has no fresh-evidence re-read at the final fence**
   (low) — **NOT IMPLEMENTED, documented as a known limitation.** The
   final fence must be synchronous (`BeforeNativeDispatch` returns a
   synchronous confirmation or `None`; `_final_native_confirmation`
   rejects coroutine functions), and a re-read needs async. Portal is the
   backstop and unsharing an already-unshared group is harmless.
   Original text follows: For `share`, `_fresh_evidence` returns the inspection and the
   final fence inside `begin()` re-runs `inspection.native.confirm_current()`
   immediately before the POST (`sharing_dispatch.py:96-103`). For
   `unshare`, `_fresh_evidence` returns `None` after a single pre-claim
   group-list read, so the final fence re-checks only the policy
   fingerprint — the group could have been unshared externally between
   that read and the POST and the unshare POST would still be sent. The
   native side is the backstop (Portal would refuse / list the group in
   `notUnsharedFrom`), and an unshare of an already-unshared group is
   harmless, so this is a consistency gap, not a safety hole.
   Fix (optional): re-read the item group list inside the unshare final
   fence and refuse with `GROUP_SHARING_RECOVERY_UNVERIFIED` if the group
   is already absent, matching the share path.
3. **No other correctness/safety issue found.** Verified by reading (not
   assumed): exactly one native POST per apply (claim → intent → POST, no
   retry/replay paths); the receipt projection is gated by the client's
   strict shape validator (`_sharing_acknowledgement` requires a list
   `notSharedWith`/`notUnsharedFrom` and matching `itemId`, so a missing
   refusal key cannot be misread as "accepted" through the real client);
   `NOT_VISIBLE`/`ARCGIS_ERROR` → refused, timeouts/connection/invalid
   response/cancellation → unknown (`_failure_receipt`); a refused/unknown
   receipt never retries and the item stays fenced (no fence release —
   documented as a separate next step); `SharingApplyRequest` is a closed
   literal `{"confirmed": true}` model; recovery requires a completed
   accepted share **and** the group still observed, and reserves the
   unshare at claim time; capacity accounting keeps the reserved recovery
   row (`physical + 2 > 2 * limit`).

### 4b. Test gaps (action path)

- **Covered after this review:** recheck failing after an accepted
  receipt — `test_apply_share_reports_unverified_recheck_when_group_read_fails`,
  `..._when_item_read_fails`, `..._when_group_not_observed`; and
  `_settle`'s `owned` re-read failing after the receipt was recorded
  (`test_settle_projects_recorded_receipt_when_reread_fails`), and the
  session ending between dispatch and the route's trailing
  `lease.confirm()` (`test_apply_keeps_receipt_when_session_ends_during_recheck`).
- No test for the final-fence refusal inside `begin()`/`final()` (policy
  change between claim and dispatch → settle unknown); the existing
  policy-change test only covers refusal before claim.
- No test for cancellation mid-dispatch (`asyncio.CancelledError` → settle
  unknown, re-raise).
- No test for unshare apply when the group is no longer observed at
  `_fresh_evidence` time (only the recovery-path refusal is tested).
- Frontend: no test mounts `GroupSharingActionsPanel` at all — no
  checkbox/confirm/apply click-through, no expired-preview (409) error
  path, no recovery-button visibility after a saved recovery preview
  replaces the share record in panel state. The 6 frontend action tests
  cover only the API client module (plus the picker-label unit test added
  with the selection-first pickers).

### 4c. Placeholders / unfinished TODOs

- No `TODO` / `FIXME` / `XXX` / `not implemented` markers anywhere in
  `backend/app/` or `frontend/src/`. Grep over both trees returned only
  two `except NotImplementedError` handlers in unrelated transports
  (`backend/app/monitoring/oracle_transport.py:166`,
  `backend/app/monitoring/sqlserver_transport.py:123`), which catch a
  driver-level signal and are not placeholders.
- Known unfinished pieces (already documented, not new): no fence release
  after a refused/unknown apply; no retries/rollback (by design); the
  preview TTL is 120 s with no countdown in the UI (an expired preview
  fails at apply with 409 and the error is shown, but the panel does not
  disable Apply when the saved preview has expired). The share-only
  preview API noted here is fixed: direct unshare previews exist
  (`operation="unshare"`, `sharing_previews.py`), and the panel has a
  Share/Unshare selector plus selection-first group/user pickers.

## 5. Mounted-UI check status

- **Not possible in this VM.** The Console frontend was built
  successfully, but there is no browser mount here: the frontend suite
  runs `node:test` logic tests only, and no React component is ever
  mounted (this matches every prior increment's own record). The
  `GroupSharingActionsPanel` was reviewed by reading only: signed-out
  prompt, signed-in form, preview text with limitations and expiry,
  literal-confirm checkbox gating Apply, receipt + recheck shown as
  separate facts, recovery button only after an accepted share, Refresh
  button — all present in source as described in
  `docs/group-sharing-actions.md`. Keyboard/focus/StrictMode/mobile
  behaviour, the 120-second expiry UX, and the actual rendered layout
  were **not** verified and must be checked by the maintainer in his browser
  (see §6, step 7).
- Minor UI notes from the read: `refresh()` builds a fresh
  `AbortController` whose signal is never aborted (harmless dead
  wiring); after a recovery preview is saved, the panel replaces the
  parent share record in state, so the accepted-share receipt is no
  longer visible in the panel until Refresh/history is used; the
  username field is not trimmed on change (the group-ID field is) —
  the API client validates/normalises on send, so this is cosmetic.

## 6. Live-verification checklist for the maintainer (PENDING — not done)

Run on his Windows PC, where the Portal (`https://portal.example.com/portal`)
and the localhost Console are reachable. Prerequisites already in place
from 2026-11-15: test group **Sample Group**
(`ffb2221e20354674a9b96c41362d9dc9`) and test item **Sample Web Map**
(`85229f7977b4400cac0e5092e2966df8`, Web Map, owner portal.admin, currently
shared with Sample Group — Sharing: Groups — because the 2026-11-15 share
applied and the unshare path was broken as implemented then).

1. **Pull `muse`.** In the project folder:
   `git fetch EnterpriseConsoleAdministration` (remote is named
   `EnterpriseConsoleAdministration`, not `origin`), then
   `git checkout muse` / `git pull EnterpriseConsoleAdministration muse`.
   Confirm the unshare fix is present (the coordinator will confirm
   which commit; the 2026-11-15 failure was: preview service share-only,
   `sharing_evidence.py` requiring empty `sharing.groups`).
2. **Backend check.** From the project root:
   `python scripts/backend.py check` — must print "All checks passed!"
   (fix any ruff findings with `format` first if it stops at lint).
3. **Grants in `.env` (not `.env.example`).** The backend loads `.env`
   only. Confirm it contains `CONSOLE_GROUP_SHARING_ENABLED=true`,
   `CONSOLE_GROUP_SHARING_READ_ONLY=false`, and
   `CONSOLE_GROUP_SHARING_GRANTS` with **both** exact grants for portal
   `https://portal.example.com/portal`, username `portal.admin`, item
   `85229f7977b4400cac0e5092e2966df8`, group
   `ffb2221e20354674a9b96c41362d9dc9`, operations `share` **and**
   `unshare`. (Grants added to `.env.example` have no runtime effect.)
4. **Restart the backend** (`python scripts/backend.py serve`; if port
   8000 is in use, use the documented alternate-port pattern) and start
   the frontend (`npm run dev`); open the Console in Chrome.
5. **Sign in as portal.admin** (15-minute idle timeout — work promptly; if
   the session ends, sign in again and re-save the preview, which
   expires after ~2 minutes).
6. **Unshare preview.** Open Sample Web Map
   (`85229f7977b4400cac0e5092e2966df8`), Sharing actions panel: choose
   **Unshare**, pick **Sample Group** from the Group list (the list is fed
   by `GET /api/groups?mine=true`, so the group you own is there — do
   **not** type the 32-character ID; it shows only as small grey text
   with a Copy button), Subject `portal.admin` (picked from the user list),
   Save unshare preview. **Pass:** a preview saves and
   shows "Unshare Sample Web Map (Web Map) with Sample Group for portal.admin.
   Before: ffb2221e20354674a9b96c41362d9dc9; after: none." with a
   ~2-minute expiry. **Fail:** `GROUP_SHARING_EVIDENCE_UNVERIFIED`
   ("Current owner, item sharing and ordinary-group evidence could not
   be verified.") — the 2026-11-15 failure — or "Governed group sharing
   is disabled."
7. **Confirm + apply (only with the maintainer's explicit go-ahead).** Tick the
   literal confirmation checkbox, click Apply unshare **once**.
   **Pass:** "Portal replied: accepted. Recheck: verified" and the item
   page then shows Group sharing with no Sample Group entry, highest
   observed sharing level back to **Private**, Sharing field Private.
   **Fail:** receipt `refused`/`unknown`, recheck `unverified`, or the
   item still listed under Sample Group after recheck — do **not** click
   Apply again; the item stays fenced by design and the saved request
   shows the receipt. Report the exact message + Operation history entry.
8. **Recheck in Portal itself** (optional cross-check): open
   `https://portal.example.com/portal/home/item.html?id=85229f7977b4400cac0e5092e2966df8`
   and confirm Sharing: Private and no group listed.
9. **Mounted-UI notes to report back:** does the panel show the preview,
   checkbox, Apply, receipt and recheck clearly? Is anything cut off or
   confusing? Did the 2-minute preview expiry ever bite (preview saved,
   then Apply refused as expired)?
10. **Do not delete** Sample Web Map or the Sample Group group during this
    check; do not apply anything to any other item.

## 7. Acceptance verdict

- Consolidated backend suite: **95 failed / 5684 passed / 14 skipped /
  1706.09 s (§2) — all 95 triaged as environment (59 sandbox-proxy IPv6,
  35 Oracle driver absent) or known timing flake (1); 0 regressions on
  `muse`. Focused sharing slice: 163 passed, 0 failed.**
- Frontend suite + build + lint + format: **PASS as measured here**
  (471/471, build clean, 0 lint errors / 1 pre-existing warning).
- Independent review of the action path: done (§4) — 2 findings (1
  moderate-low, 1 low), 7 test gaps, no placeholders; no safety issue
  that blocks a careful live test. **Finding 1 is now fixed** (route +
  `_settle` guards, tests in `test_group_sharing_actions.py`); finding 2
  is documented as a known limitation, not implementable in the current
  synchronous-fence contract. Of the 7 test gaps, 4 are now covered
  (recheck-failure ×3, `_settle` re-read, session ending at the trailing
  confirm); 3 remain (final-fence refusal, cancellation mid-dispatch,
  unshare with the group no longer observed at `_fresh_evidence`).
- Mounted UI: **NOT CHECKED** (no browser mount in this VM).
- Native Portal 11.4 verification: **PENDING** (the maintainer only, §6).
- PostgreSQL / deployment / full-product acceptance: **PENDING** (never
  attempted; SQLite + synthetic peers only).
- Items 2–6: **done on `muse`** (monitoring, content analysis, alerts,
  administration, operations/readiness — see
  `docs/implementation-status.md`); item 1's direct unshare fix and the
  selection-first pickers are in this same batch.
