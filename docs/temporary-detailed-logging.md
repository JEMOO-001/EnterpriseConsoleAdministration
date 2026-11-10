# Temporary detailed logging: implementation and acceptance contract

Status: internal Console grants, current default-administrator admission, separate
backend recovery identity, settings preservation, private baseline, durable admission/dispatch,
recovery claims, fixed native restoration, finite coordinator, private reservation
cleanup and opt-in worker foundations have local verification. The four governed API
routes now have focused313/full3140-test proof and independent review. The UI below
has88-test/lint/format/TypeScript/build proof and source review; mounted/live proof
remains pending. Feature and recovery worker
default disabled. This is a partial monitoring slice under specification8.3.

Current public backend contract: [governed API](log-debug-api-contract.md).
Manual synthetic setup and reported/timeout scenarios: [logging fixture](log-debug-fixture.md).

## Console workflow

Open **Logs Center → Current logging settings** and choose a Portal or configured
Server. **Preview logging change** reads the complete settings and verifies current
authority/recovery admission. Review the source-wide impact and preserved values,
then select the confirmation checkbox before **Apply FINE for 15 minutes**. One
reviewed preview permits one UI attempt; a response error never causes automatic replay.

**Read saved status** contacts only Console storage and does not extend the session.
**Recheck source now** explicitly reads fresh native evidence under the original
session/current authority. It is disabled while a known pre-intent recovery retry is
scheduled; the independent current-settings read remains available. **Reopen this
saved logging action** stores only an opaque action/source selection in an internal
link. Reloading that link reads status and does not reconstruct apply consent.
**Close saved view** clears that local selection; action history/recovery remains.

Account/source changes abort owned browser requests and hide old facts. Aborting a
browser request does not prove that a native edit never reached the source. The UI
separates reported transport, observed FINE, unknown completion and confirmed baseline;
conflicts/block reasons remain visible. Activation still requires explicit backend
configuration and real native/recovery compatibility checks. Frontend88 tests, zero
lint warnings/errors, formatting, TypeScript and production build passed. Source review
is clear; mounted/responsive/StrictMode browser proof remains pending under the existing
browser block. No live edit or real configuration change was performed.

## Opt-in worker lifecycle — 2026-10-15

CONSOLE_LOG_DEBUG_RECOVERY_WORKER_ENABLED defaults false. It is separate from
CONSOLE_LOG_DEBUG_ENABLED and exact new-action grants. The application constructs
the worker using existing storage, native HTTP transport and request semaphore, then
starts it only under this explicit opt-in. No real setting was changed during development.

One periodic task runs bounded, serialized cycles: up to four expired reservation
cleanups, then one native recovery page. Successful cleanup removes its reservation
from subsequent selection; native pages retain a private fixed-cutoff cursor. No
recovery credential permits local zero-intent cleanup only. Native work always uses
the separately configured identity and fresh source/settings/native authority checks.

Worker disable/tenant fences do not consume recovery failure budgets. Genuine recovery
credential/configuration rejection retains its durable block policy. Cancellation
after intent still records uncertainty, retains the lock and prevents automatic replay.
Stop cancels active and queued passes once, drains their bounded outcome writes and
rejects later pump calls before queuing. Concurrent stop callers cannot permit an
early restart. Runtime drains recovery before job shutdown and database closure.

Private status contains state, timestamp, abandoned count and latest native-pass counts.
It is not a complete duty inventory or proof that every action is restored. Original/
restore unknown and unrecorded attempts remain unresolved; no public recovery/force
retry/settlement route is exposed. New API admission requires a synchronous live-worker
readiness fence tied to a fresh owned pass/configuration and both wall/monotonic time;
observing a waiting status or manually pumping the worker is insufficient.

Focused424 tests/84.07s and Ruff/fifteen-file formatting passed; independent source/test
review clear after revocation-budget and queued-shutdown regressions were fixed.
Full backend owned47667 passed3015 tests,13 environment skips,one existing TestClient
warning/359.97s; Ruff/305-file formatting clear. Prior full2962 predates cleanup/worker. Actual
operations_runtime tests cover default-off behavior and teardown order after failed start.
No frontend, schema, real credential/runtime migration or live Portal mutation was added.

## Internal recovery scheduling — 2026-10-11

One private pass selects up to four duties through a tenant-scoped keyset page with
a fixed due-time cutoff. It requires complete current settings and fresh native
administrator admission from the separate recovery credential before a restore claim.
The captured prior level is restored only while source identity, FINE and preserved
settings still match. A fresh baseline then confirms restoration; an acknowledgement
alone does not release the lock. Settled restore requests can be rechecked after
restart without sending another POST. Unknown requests remain manual duties.

Persisted check progress gives transient failures 60-second then 120-second backoff,
followed by manual-required status at the third failure. Known configuration/authority
refusals block immediately. Claim admission rechecks this progress after SQL admission.
Failure events retain the original owner and use no verified executor; admitted
rechecks record the separately verified account. Each duty has a 90-second deadline.
The coordinator remains internal; the later opt-in worker lifecycle is described above.
No public workflow is implemented.

Focused306 tests/53.71s and ten-file lint/formatting passed. Independent production
and test review is clear. Full backend owned78660 passed2962 tests,13 environment
skips,one existing TestClient warning/375.15s; Ruff/302-file formatting clear on2026-10-15.
Old full79757 is unavailable; prior full2887 applies
to the earlier restoration foundation. Later cleanup/worker progress is above.
Lost original intent, explicit manual uncertainty settlement and API/UI remain unfinished.

## Native operations and limits

Esri documents an authenticated POST to `logs/settings/edit` for
[Portal](https://developers.arcgis.com/rest/enterprise-administration/portal/edit-log-settings/)
and [Server](https://developers.arcgis.com/rest/enterprise-administration/server/editlogsettings/).
The Server edit affects the site. Tokens belong in the POST body, and endpoint
permission must be checked against the actual target. Current privilege descriptions
are not a live ArcGIS11.4 compatibility proof.

The first workflow should change only the native level to FINE for a fixed15 minutes,
then restore the captured previous level. Directory, retention and Server error-report
settings must be preserved. Do not assume omitted edit parameters preserve values;
prove the selected native request shape through synthetic transport tests and retain
an explicit real11.4 verification requirement. There is no browser-owned native URL,
arbitrary body, duration, directory or credential.

## Required behavior before shipping

1. Exact backend Console grants are separate from a Portal role recorded at sign-in.
   Start disabled and read-only by default. Preview and apply require a current
   verified actor, explicit allowed source/action, original session/CSRF/origin checks
   and actual native authority. Do not infer write permission from a settings read.
2. Preview captures the source identity, previous safe settings, proposed FINE level,
   site-wide impact and restoration requirement. Missing/invalid settings or missing
   restoration setup must refuse apply. Private paths/raw credentials stay outside
   responses, traces and browser caches.
3. Persist the private snapshot, actor, action, source witness, deadline, audit record
   and restoration obligation before any native POST. One physical native target
   cannot have two overlapping windows, including different configured aliases or
   operators addressing the same native admin base. Lock by canonical Portal,
   target kind and native admin base; separately retain and recheck organization
   and registration witnesses. A single-use, short-lived preview must refuse drift, replay,
   another actor, changed session/source/grants and unavailable storage.
4. Use a fixed native write transport with no blind retry. Ambiguous response,
   timeout, cancellation or process death after dispatch must leave a durable
   reconciliation/restoration obligation rather than claim the update failed safely.
   Confirm the applied level with a new fixed read and distinguish sent/confirmed.
5. Restoration must survive process restart and must not rely on the original browser
   session. Use separately configured backend restoration authority, never a saved
   browser token. Recheck source identity and current settings. Preserve external
   changes; mark a conflict for recovery rather than overwrite a different level or
   unchanged settings that no longer match the snapshot.
6. A late/restarted worker attempts due obligations with durable claim/lease/progress,
   bounded retries and audit outcomes. Console downtime can delay restoration until
   it runs again; the UI must expose overdue/conflicted/failed states accurately.
   Turning on read-only mode prevents new changes while preserving explicitly
   authorized recovery obligations under their documented policy.
7. Recheck exposes captured source/time, previous/applied/current level, restoration
   deadline and actual evidence. Keep the UI small: choose source, preview, explicit
   apply, status/recheck and recovery. No success toast should imply native proof.

## Private reservation cleanup — 2026-10-15

Implemented internally as `LogDebugStore.abandon_reservation(expected, portal=...)`.
Focused237 tests/39.88s, Ruff/eleven-file formatting and independent source/test review
pass. Both SQL race orders have an admission barrier; actual Portal/Server writers
refuse before HTTP after cleanup. No public endpoint or background cleanup is enabled.
Full2962 predates this increment; the contract and remaining uncertainty limits follow.

An expired reservation can be completed as `not_applied` only when local records
prove that this action never committed native dispatch intent. This is not native
restoration evidence. Preserve its original owner, snapshots and deadline as history.

Under shared SQL admission, require the exact current reserved record and version,
the same canonical tenant, its owned physical lock, exactly one valid reservation
audit and no other events, recovery claim or check-progress row. Sample the clock
after all SQL reads, reject backward time and require the original preview expiry.
Commit state, null-executor `reservation_abandoned` audit and exact lock deletion
atomically. The short storage unit drains cancellation. No expired browser session
or native credential is needed to establish these local facts. Existing migration
guards already recognize `not_applied`; no schema change was needed.

Tests must cover independent database races against dispatch and duplicate cleanup,
restart, exact/waited expiry, stale or corrupt facts, rollback, cancellation draining
and downgrade/reupgrade. Whichever operation wins SQL admission determines the
outcome: an abandoned action cannot dispatch, and a committed intent cannot abandon.

| Durable facts | Safe conclusion |
|---|---|
| Expired reservation with proven zero intent | `not_applied`; release the owned lock |
| Original or restore intent without an outcome | Unrecorded attempt; retain the lock |
| Any original or restoration `unknown` | Manual-required; no automatic repeat or release |
| Settled attempts and a fresh exact original baseline | Admitted recheck may confirm `restored` |
| Settled attempt still FINE or externally changed | Retain recovery/conflict; no blind repeat |

Process death, lease expiry, administrator permission and repeated baseline reads
do not establish completion of an unknown remote request. No acknowledgement-based
settlement or manual repeat will be exposed without a concrete native completion
verification mechanism and proof against late remote application. A future manual
recheck may record current evidence while retaining uncertainty and the lock.

## Implemented foundation and proof — 2026-10-10

`CONSOLE_LOG_DEBUG_ENABLED` defaults false and grants default empty. Exact grants
bind canonical configured Portal, case-sensitive verified username and Portal or
configured Server alias; duplicates, unknown sources and another tenant are
refused. This Console permission is independent of native authority and must be
constructed from current configuration for each admission. A flag or grant does
not expose any native write capability.

Private `LogDebugBaseline` validates complete native level, absolute Windows log
directory, integer retention and Server error-report count; OFF and zero remain
explicit. Its serialized recovery snapshot contains a directory digest, never the
path. Comparisons detect source, level and preserved-setting drift. Internal native
fields explicitly preserve supported settings when changing only a recognized
level. These pure models perform no network or filesystem access and confer no
session, source-identity or native authorization.

Foundation checkpoint `5f9e948`: full backend **2580 passed,13 environment skips,one existing TestClient warning
/307.13s**, Ruff/273-file formatting clear. The focused authority/baseline gate
passed132 tests /21.02s before a final defensive count guard; the full gate covers
the final source. Independent local production/test review is clear. No frontend,
dependency, schema, real environment configuration or native system changed.

## Admitted private baseline read — 2026-10-10

Historical checkpoint. Remaining-work wording below describes this checkpoint;
the accepted2026-10-11 transport/reconciliation section gives current progress.

The internal `NativeLogSettingsService.read_baseline` now captures complete private
settings through the existing fixed native read transport. It checks original
session, shared admission, current configured source, Portal organization and
unique Server registration before returning. Final identity revalidation, timeout,
cancellation, ended session or configuration drift withholds the private capture.
Unavailable or incomplete native settings refuse a baseline with fixed safe text;
a successful read still supplies no native write authority.

The capture is request-local, including concurrent calls to the same service. Its
safe source snapshot hashes identity facts and the physical native admin base.
Aliases sharing that base produce the same physical key; organization/registration/
public-base drift changes the separate identity digest. Hashes implement no durable
lock themselves. Raw paths and witnesses stay outside the existing public response;
public current-settings reads retain their previous missing/invalid evidence behavior.

All backend tests: **2619 passed,13 environment skips,one existing TestClient warning
/308.46s**; Ruff/formatting clear on eight files covering the changed native source
and tests. Independent local production/test review is clear. The initial inspection
runner selected the full test suite; its bounded pattern mapping is now explicit
and CLI parsing passed. Frontend remains unchanged and previously verified. No
write endpoint, schema/dependency change, live native contact or new external source
transfer was added.

The subsequent durable foundation is described below. Native dispatch, restoration
authority/worker and preview/apply/recheck API/UI remain unfinished.
The seven requirements above remain acceptance conditions, not completed features.

## Durable preview and reservation foundation — 2026-10-10

Historical checkpoint; current transport/recheck progress and remaining work are
in the2026-10-11 section below.

Internal `LogDebugStore` persists a two-minute preview scoped to exact Portal,
operator and backend session digest. A fresh complete baseline and source identity
must match before the preview is consumed once. Shared SQL admission and a unique
physical-target lock prevent overlapping reservations across aliases/operators and
independent Database compositions. Reservation, fifteen-minute recovery deadline
and audit event commit together before any future native dispatch. Cancellation
drains the short owned storage transaction and preserves a committed obligation.
A reserved state proves only durable admission; it does not prove a native change.

Snapshots contain safe settings and directory/source digests, never raw paths,
native witnesses or browser credentials. Previews are bounded per operator and
globally; expired unused previews may be purged, while reserved obligations and
locks remain. Expiry is checked after waiting for SQL admission. A backward server
clock refuses reservation before mutation. Pre-commit statement/audit failures roll
back the reservation; unavailable storage withholds success. A connection failure
during commit can leave its outcome unknown and requires later reconciliation.
Corrupted stored facts refuse reads safely.

Migration `0007_log_debug_obligations` adds private actions, locks and audit events.
Online downgrade holds the shared work admission gate and refuses unresolved
obligations; offline downgrade is refused. Real temporary SQLite migration,
metadata, preservation, reopen, concurrency, fault and cancellation regressions pass.
PostgreSQL SQL compilation/order is checked; live PostgreSQL concurrency is pending.
No configured runtime database was migrated.

Focused gate: **138 passed /29.03s**, Ruff/eight-file formatting clear. Independent
local production/test review is clear after expiry-wait, downgrade-lock and backward-
clock findings were fixed. Full backend **2649 passed,13 environment skips,one
existing TestClient warning /315.18s**; Ruff/280-file formatting clear. Frontend
is unchanged at its prior66-test/lint/format/types/build proof.

This internal store has no public API, native dispatch, lock release or restoration
worker. Its future caller must check current Console grants, original session,
native write authority, source fences and separately configured recovery setup.
Next: fixed native POST without blind retries; durable dispatch/ambiguity/recheck
states; restart-safe separately authorized restoration and conflict handling;
explicit preview/apply/status/recheck API and UI. The full workflow remains unfinished.

## Durable dispatch intent and outcome audit — 2026-10-10

Historical checkpoint; its pending-gate/next-transport wording is superseded by
the accepted2026-10-11 transport/reconciliation section below.

The internal store now commits one dispatch intent and audit before a future POST.
Fresh admission, actor/session, baseline/source, physical-lock ownership and expiry
are checked before the CAS transition. A private receipt binds the intent to action,
owner, session digest, physical target and version. Cancellation/final admission
failure withholds the receipt while preserving any committed obligation.

Audit-only outcome recording intentionally survives browser expiry/sign-out or changed
grants/configuration. Every reported/refused/unknown transport outcome becomes
`needs_recheck`; no acknowledgement proves effective application or releases the lock.
The original recovery deadline is retained, even for a late completion. Failed audit
or backward clock leaves intent unresolved. Restart must reconcile, never retry an
uncertain native POST. These storage methods enable no native transport/API/worker.

Independent source/test review is clear. Final focused/full checks are pending;
the reservation foundation2649-test proof above is historical for these new changes.
Next: fixed native transport and separately configured native authority/recovery,
fresh recheck/conflict handling and verified lock release, then explicit API/UI.

## Proof and continuation

### Separate restore-only backend identity — 2026-10-11

`CONSOLE_LOG_DEBUG_RECOVERY` is an optional backend secret JSON object with
`username`, `token`, timezone-aware `expires_at` and unique `sources`. Sources must
be Portal or configured Server aliases. Leave it unset by default. Partial/invalid
configuration and reuse of CLI/collector credentials refuse safely; all its fields
are excluded from representation/serialization. Interactive orchestration must
also compare the original session token without retaining it.

The request-local credential retains current configuration/selected target and
separation fences, sticky rejection and a monotonic expiry bound. Preflight requires
expiry beyond the actual recovery deadline plus120 seconds; native use stops30 seconds
before expiry. Rotation/removal invalidates admitted credentials. Disabling new
actions or removing their grants preserves separately authorized recovery; it does
not erase the stored duty. Setup alone never proves native authority. A future worker
must independently verify the recovery administrator while retaining and auditing
the original operator's obligation. Downtime can still require secret rotation.

Focused167 tests/4.98s and Ruff/five-file formatting pass. Synthetic fixed HTTP and
current native admission use the separate recovery account after browser signout.
Revocation while waiting for HTTP contacts nothing; current target/credential drift,
expiry/rejection/clock changes and Unicode-safe comparisons are covered. Independent
review is clear after its comparison finding was fixed. Full backend2799 passed,
13 environment skips,one existing TestClient warning321.54s/Ruff/291-file formatting
clear includes final authority/recovery identity source. No
worker, durable recovery claim, restoration POST or public API/UI is enabled yet.

### Durable recovery claim and fixed restoration — 2026-10-11

Private recovery storage admits a due action only after its original dispatch has
a reported completion. It retains original ownership, validates the physical lock
and complete current record, and audits the separate executor. Pre-intent leases
last30 seconds and have at most three generations. Only an expired claim without
restore intent may be reclaimed. Claims and receipts expose no browser contract.

Restoration requires a fresh, later matching FINE inspection and current native
administrator admission using the same credential owner as the request client.
Complete supported settings are preserved while restoring the captured previous
level. A ten-second monotonic send window is bounded by the committed claim lease.
Its synchronous final check runs immediately before HTTP, after cancellation and
credential checks. Slow responses after that send window may still be audited;
the window does not claim that remote processing ended.

Committed intent prevents another restore POST. Reported/refused/unknown completion
is audited independently of an ended browser session, recovery permission or lease.
All outcomes retain the lock for recheck. Original or restoration uncertainty cannot
be discharged through elapsed time or a baseline read. Fresh baseline evidence
completes the recovery row and releases the target lock only when both attempts are
settled. Changed settings remain a conflict and are never overwritten automatically.

Focused transport321 tests/25.72s and storage199 tests/47.46s passed with Ruff/formatting.
Independent production/test review is clear after credential binding and asynchronous
final-check misuse fixes. Full backend2887 passed,13 environment skips,one existing
TestClient warning/434.86s/Ruff/297-file formatting clear. Migration0008 and its guarded
downgrade were exercised only on isolated test databases. The coordinator, reserved/
lost-intent handling, explicit manual uncertainty policy and public API/UI remain
unfinished; this implementation is internal and unwired.

### Current native administrator admission — 2026-10-11

The initial supported path requires a fresh exact, enabled `org_admin` self account
in the configured Portal organization. Since 2026-10-22 it also refuses any present
non-empty or malformed `roleId`: Esri reports custom administrative roles as
`role: org_admin` plus their `roleId`, so only an absent, null or empty `roleId` is
accepted as the default administrator role (documented contract; real 11.4 shape unobserved). It does not use a role saved at sign-in or
infer permission from a successful settings read. For Server it checks configured
registration and `owningSystemUrl`, then repeats source/role/organization fences
after token exchange. The private request-local permit has a15-second monotonic
deadline and sticky expiry; exchange/final validation count toward Server token use.
Original session/credential and current source configuration remain required.

This first path follows the default-administrator federation behavior documented
for [ArcGIS Enterprise11.4](https://enterprise.arcgis.com/en/portal/11.4/administer/windows/administer-a-federated-server.htm)
and [Portal log administration](https://enterprise.arcgis.com/en/portal/11.4/administer/windows/work-with-portal-logs.htm).
Custom roles are currently unsupported here; this is not a claim that all custom
administrators lack native permissions. Actual native APIs still authorize the POST,
and live11.4 compatibility/permission verification remains pending.

Focused294 tests/4.63s, Ruff/two-file formatting and independent local review are
clear after monotonic expiry and post-exchange revalidation fixes. Tests include
role/identity/organization/owner/registration drift during exchange, delayed token
use, positive backward clock changes and expired-permit revival. The full2713 proof
below predates this pair. Recovery claims/worker, unknown-outcome policy
and public API/UI remain unfinished; no production write is enabled.

### Fixed native transport and reconciliation — 2026-10-11

Historical full-suite proof for this increment; current authority progress is above.

Internal FINE writes use fixed Portal/Server paths, complete preserved fields and
body-only correct credentials. The required committed-intent callback is followed
by session/credential confirmation. Cookies, redirects, retries, arbitrary targets
and form/credential overrides are refused; native HTTP remains bounded/cancellable.
Acknowledgement is distinct from a newly observed effective level.

Fresh recheck requires exact owner/version/physical lock and a timestamp strictly
later than the current state update, at most90 seconds old after SQL admission.
Matching FINE is active; source/preserved-setting/level drift is conflict with no
native overwrite. Settled dispatch plus original-baseline confirmation releases
the lock atomically with state/audit. This proves settings at that read time, not
who restored them or whether FINE was briefly applied. Unknown dispatch stays
unresolved even after the deadline and baseline reads: the remote POST may finish
later. A separately authorized settling/manual recovery mechanism is still owed.
Already-FINE previews refuse a no-op window.

Final focused transport310/9.18s and reconciliation94/10.18s tests pass with Ruff/
formatting. Independent source/test review is clear after stale-read and early
unknown-outcome release fixes, including late remote apply after cancellation and
actual fixed GETs, SQL-wait stale proof, atomic fault/revocation rollback and owned
cancellation draining. Full backend2713 passed,13 environment skips,one existing
TestClient warning314.21s/Ruff/285-file format clear; previous2649 full proof is
historical. Current native authority, restoration setup/worker and public API/UI
remain unfinished. Production composition and live native systems are unchanged.

Cover fixed POST shape/token placement, parameter preservation, fresh authority,
identity drift, unsafe native responses, CSRF, actor isolation, replay/overlap,
storage refusal, cancel/deadline phases, ambiguous dispatch, restart recovery,
external-change conflict and actual restore/recheck through synthetic native peers
and real durable storage. Review production, tests and UI independently; update
status/security/design and save a clean checkpoint only after the slice passes.

No live apply/restoration or deployment is authorized unattended. Missing real
credentials and setup do not justify skipping local implementation, and this
contract does not complete the product or authorize an external source transfer.
