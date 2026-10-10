# Current native logging settings

Status: implemented and verified locally on 2026-10-10. Mounted visual and live
ArcGIS Enterprise 11.4 compatibility remain pending. This read does not complete
roadmap step 6 or enable temporary detailed logging.

## Use

Open **Logs Center**, choose a Portal or configured Server in **Current logging
settings**, then select **Read current settings**. The manual panel shows the
captured logging level, native retention in days, and Server error-report limit
per machine. Native OFF and zero remain explicit values. Missing or invalid fields
stay unknown; the Server-only limit is not applicable to Portal.

During a reread, after a failed reread, or after the account/source changes, old
settings and their trace link are withheld. A successful fresh read replaces them.
The panel does not poll automatically or change any settings. Captured settings
are not proof of available historical events, complete coverage or system health.

## Native contract

`GET /api/monitoring/log-settings?source=Portal` accepts exactly one supported
configured alias. Unknown aliases, duplicate selectors, extra fields and local
Console/IIS sources are refused before native contact. The existing authenticated
Reader, source transport, shared admission, session confirmation and private trace
boundaries apply.

The fixed native GET uses `f=json` at Portal `portaladmin/logs/settings` or the
configured Server's `logs/settings`. Esri documents these resources for
[Portal](https://developers.arcgis.com/rest/enterprise-administration/portal/log-settings/)
and [Server](https://developers.arcgis.com/rest/enterprise-administration/server/logssettings/).
Current documentation's privilege list is not proof of deployment-specific 11.4
permission; the native response remains authoritative.

Portal organization identity is checked before and after the read. Server reads
require a current unique organization/registration witness, one Server credential
exchange, and a final registration check without another exchange. Current source
configuration, original session and one 90-second native inspection budget include
shared admission and final source verification. Identity changes, cancellation,
expired sessions and a deadline withhold the settings result.

Only the recognized native log level and strict bounded integer fields leave the
native response. Directory paths, raw settings, credentials and private witness
identifiers are excluded from public results and operation storage. A native
permission failure remains an unavailable observation with unknown values; a
handled observation can have a completed Console trace with failed native steps.
Genuine Portal credential rejection ends its own session. Server-token rejection
does not expire the unrelated owning Portal credential.

## Internal private baseline extension — 2026-10-10

The same native read service can now produce an internal complete private baseline
for the future governed action. It returns only after final source/session/identity
revalidation and refuses incomplete settings, while the existing public read keeps
its current missing/invalid evidence behavior. Request-local captures never cross
concurrent calls. Serialization-safe source fingerprints support future drift checks
and physical-target locking; no lock or native write authority is implemented yet.
All backend tests2619/13 environment skips/one existing warning308.46s and changed-
source Ruff/eight-file formatting passed; independent local source/test review clear.
See [the unfinished governed workflow](temporary-detailed-logging.md).

## Storage cancellation correction

Short durable trace writes now run in an owned, deadline-bound task and drain before
caller cancellation propagates. Pending cancellation is delivered before a native
request can begin. Ordinary transactions and native requests remain cancellable.
Discarded exceptions from an expired owned deadline release their stopped traceback
frames through Python's public API, after session cleanup has unwound. This avoids
retaining an invalidated SQLite cursor and transaction lock. Ordinary failures keep
their exception details internally. No driver, dependency, schema or global exception
handler was changed. Each backend test run now owns a fresh temporary directory.

## Local evidence

- Native settings checkpoint `f89f8a5` full backend gate: **2,519 passed, 13 environment skips, one existing TestClient
  deprecation warning in 312.35s**; Ruff and 268-file formatting passed.
- Settings and surrounding admission/auth/monitoring/tracing gate: **535 passed
  in 76.83s**; Ruff and eight-file formatting passed.
- Storage/trace cancellation gate: **73 passed in 24.21s**. Actual pending SQLite
  statements, repeated/native/AnyIO cancellation, deadline rollback, healthy later
  transactions and bounded disposal are covered. Independent source review is clear.
- Production-bound synthetic preview fixture gate: **12 passed in 5.60s**. It covers
  owner/reader isolation, fixed native exchanges, zero/OFF/missing values, safe
  permission observations, source changes, expiry and actual private traces.
- Frontend: **66 tests**, lint, formatting, TypeScript and production build passed;
  seven focused settings tests include real QueryObserver failed-refetch recovery.
- The approved scoped Claude Opus 5.5/Extra High review completed read-only. Its
  stale-result finding is resolved and root reviewed the final composition and tests.

Browser preview remains blocked; no alternate browser or automation bypass was
used. No live Portal/Server contact, mutation, deployment or host setting change
occurred. Optional native-driver compatibility is not established by these tests.

The specification's 15-minute detailed-logging action still requires governed
preview/apply, native authorization, durable restoration, drift checks and audit.
See [the next acceptance contract](temporary-detailed-logging.md).
