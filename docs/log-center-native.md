# Console and IIS evidence in Logs Center

Logs Center now reads private Console operation history and explicitly granted
IIS agent snapshots alongside the existing Portal/Server readers. These are
bounded read-only evidence sources. No Portal logging settings, native files or
existing reports are changed.

## Setup and source selection

Sign in to the Console and open **Monitoring → Logs Center**. **Private Console
operation history** reads the existing durable store and requires no extra
outbound credential. It covers only the exact signed-in account and configured
Portal. Keep the existing versioned storage migrated:

```powershell
python scripts/backend.py migrate
python scripts/backend.py storage-status
```

For IIS, configure the read-only Windows agent's trusted IIS files and a Console
host source with independent backend credentials and an exact Portal/account
read grant. See [agent setup and native limits](agent-readers.md). The Logs Center
catalog reuses the actual `HostMetricRuntime` grants and configuration; a Portal
role alone grants no agent access. Missing configuration remains unavailable
evidence rather than an invented empty file or healthy host.

`GET /api/monitoring/sources` returns the permitted source catalog. Console's
selector is `Console`; IIS selectors have the form `IIS:<40 lowercase hex>`.
An IIS selector hashes a versioned tuple of the configured host alias and its
canonical HTTPS agent base. The private URL and credentials are not returned or
accepted through the query. Changing a source's agent base changes its selector;
reusing an alias cannot expose the previous target's saved warnings. Read-key
rotation does not change the source identity, while current authorization still
applies. Exact grants precede credential-bearing configuration lookup and agent
contact, including after admission waits. Session/grant/source confirmation also
surrounds projection, storage commit and retained response work.

## Query contracts

`GET /api/logs` accepts a catalog `source`, aware `from_time`/`to_time`, `level`
and safe diagnostic `text`. Console/IIS windows must be increasing, no longer
than 24 hours, within the last 90 days and not in the future. The browser uses
local-time controls and sends timezone-bearing values. The default minimum level
is `WARNING`.

| Source | Additional supported filters | Deliberate limits |
|---|---|---|
| Portal/Server | Existing machine, service, user, request-ID and supported component filters | Existing remote trust, filter and scan contracts remain in force. |
| Console | Optional exact 32-hex Console trace ID in `request_id` | No machine, service, user or component filters; severity/text apply after the newest-record scan bound. |
| IIS snapshot | None beyond level, safe text and time | No machine, service, user, request-ID or component filters; these are snapshot records, not arbitrary native-file queries. |

Changing source remounts its additional-filter controls, removing unsupported
values before submission. The backend independently rejects unsupported fields
before private collection access or agent contact. The existing request audit
may still record the attempted inspection. Diagnostic text searches only fixed safe wording,
never original messages or private subjects.

## Console semantics

The reader selects at most the newest 200 available private records in the window,
ordered by completion time or start time while running, with ID as a stable tie
breaker. One additional row establishes truncation. Finished trace retention
defaults to 30 days and 5000 finished records per exact Portal/account; caps or
expiry can shorten available coverage. Windows extending beyond retention,
truncation, malformed records and omitted request steps mark coverage incomplete.
A completed bounded response does not recover records already pruned.

Console diagnostics use allowlisted operation titles, recorded statuses and fixed
failure-class guidance. Success/running classify as INFO, cancellation/interruption
as WARNING and failure as SEVERE. Unknown operation/error classifications stay
fixed safe wording; stored messages and subjects are never projected. Pattern
groups distinguish operation types rather than assigning one operation's title
to unrelated records.

Native elapsed values are total Console operation spans in milliseconds. Zero
remains zero and absent/invalid duration remains unknown; this is not an individual
HTTP phase. `trace-<32 hex>` references link to that account's existing
`/traces/<id>` record. They do not establish an end-to-end user network trace, and
the underlying record may expire before a retained warning projection does.

## IIS snapshot semantics

The existing granted host read supplies validated projected IIS records from
explicitly configured trusted files. The Logs Center projector examines at most
600 retained records in private file-alias order, then sorts matched events by
timestamp and stable key. Reaching that bound is a prefix scan, not a claim of
the globally newest 600 native events. Scanned counts describe retained records
examined here; separate file bytes/rows describe the agent's bounded native read.

IIS evidence is always incomplete for the requested historical window, even when
the snapshot contains no matches. File rotation, configured-file selection,
access failures and byte/row/retained-record bounds can omit events. Source
observations distinguish **Limited evidence**, **Not configured** and
**Unavailable**; host health remains unknown.

HTTP 5xx classifies as SEVERE, 4xx and unusable status as WARNING, and other
responses use their fixed INFO classification unless a native Win32 error warrants
WARNING. Safe summaries preserve native HTTP status, substatus and Win32 codes.
IIS `time-taken` remains milliseconds, including actual zero; absent values remain
unknown. Raw messages, file paths, request URLs, identities and IP addresses are
withheld. Identical projected records are conservatively collapsed; distinct
request multiplicity and unique totals cannot be established. Repeated snapshots
must not be accumulated as a lossless event ledger.

## Saved warnings and tail

Explicit inspection saves an account-private projected warning/error collection.
**Read saved warnings** uses `GET /api/monitoring/latest?kind=logs&source=selector`
and rechecks the current IIS selector/grant before retained access and response.
INFO and lower levels are omitted from saved warnings, with retention omissions
marked incomplete. Native event retention is up to 90 days, subject to the existing
2 MiB payload bound, 80 collections per account/kind and 1000 per Portal/kind.

Saved projections may outlive their original Console trace or IIS file, but cannot
recover uncaptured or already unavailable source evidence. Original retention
and scan limitations remain alongside the saved data. Collections and overlapping
snapshots must not be summed as unique occurrences.

Console and IIS advertise `live_tail=false`; their tail requests are rejected and
the browser offers tail only for Portal/Server sources. Fixed unattended Console/IIS
snapshot plans now reuse these readers within the existing monitoring jobs and
schedules. Local-only plans do not freshly verify the Portal account/token; source
coverage remains incomplete. See [native log collectors](native-log-collectors.md).
Separate database/host metric schedules retain their documented scope.

## Local verification — 2026-10-09

Focused gates passed Console **37**, IIS **39**, and Logs Center/API **34** tests;
independent bounded reviews separately cleared each gate and the integrated
source/session/grant boundaries. Commands from the repository root:

```powershell
python scripts/backend.py check --slice console-logs
python scripts/backend.py check --slice iis-logs
python scripts/backend.py check --slice log-center
```

The full backend gate passed **1,418 tests**, with 13 environment skips and one
existing Starlette TestClient deprecation warning, in 164.99 seconds. Ruff and
194-file formatting passed. Frontend **19 tests**, lint, formatting, TypeScript
and production build passed; format/types/build passed again after the final
Limited evidence label correction.

The controller's synthetic workflow verified IIS 200/403/500 with native 0/1500 ms,
saved warnings containing 403/500 with INFO omitted, four Console records grouped
by their actual operation, and a matching private completed trace link. Switching
from Portal with a filled Machine filter to Console removed unsupported fields.
At the 390px mobile viewport, document/client width stayed 375/375 and the table's
341px region contained its 579px scroll width; focused ArrowRight moved horizontal
scroll to 4px after the frame flush.

A fresh read-only UI review inspected current source and all four captures in
`.impeccable/review/log-center-native` and returned **Ship for this scoped extension**.
The reviewer did not rerun browser interactions or automated gates. No live Portal,
native IIS deployment or real host connection was exercised. Whole-roadmap
completion and consolidated final handoff remain separate work.
