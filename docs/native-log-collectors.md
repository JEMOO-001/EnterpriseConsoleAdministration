# Unattended Console and IIS log snapshots

This locally implemented increment uses the existing `monitoring_collection`
job and schedule system. It does not complete roadmap step 6.
Backend operators configure fixed warning/error log plans for `Console` or
the current opaque `IIS:` selection, alongside existing Portal/Server plans.
The existing eight-plan cap and one selection per kind/source remain.

Native-only runs retain fixed logical source steps. Mixed runs retain actual
remote request steps and native collection IDs/coverage; native reads in mixed
runs do not yet have separate logical step durations. No HTTP facts are invented
for local history or agent snapshot projection. Each native-only logical span
includes acquisition and private snapshot storage; it is not an isolated SQL or
HTTP exchange measurement.

## Configuration

Set the existing `CONSOLE_MONITORING_COLLECTION_PLANS` after configuring a separate
collector username, token and timezone-aware expiry. The default empty list
enables no monitoring jobs. A fixed Console plan is:

```json
[{"kind":"logs","source":"Console","window_seconds":120,"level":"WARNING"}]
```

For IIS, use the exact current opaque `IIS:` source returned by the signed-in Logs
Center catalog. Configure the existing host source and exact Portal/account read
grant separately; an alias or copied obsolete selector cannot replace that grant.
These plans use the existing Collector jobs screen and durable schedules. See
[monitoring collector setup](monitoring-collectors.md) for shared limits and controls.

## Evidence and storage boundaries

Local-only plans use the separately configured collector identity, expiry and
exact durable job owner. They do not borrow a browser credential or extend browser
idle activity. They make no Portal request, so current Portal token validity,
account enabled status and privileges remain unverified. Remote or mixed plans
retain the existing Portal identity verification before remote collection.

Console snapshots cover only the collector account's safe private operation
diagnostics. The current collector trace is excluded before the newest 201-record
query bound, preventing it from displacing another record. The existing 200-record
projection, trace retention and fixed safe wording remain in force.

IIS plans require both the current backend configuration grant and actual host
runtime grant for the exact Portal/account. The selector hashes the source alias
and canonical agent base; changing the physical base invalidates the old selector.
Agent read-key rotation retains that physical identity. After both grant checks,
the collector captures the configured/runtime key in memory and withholds evidence
if either key changes or the two configurations disagree. Collector token/expiry
replacement also stops the pending attempt. No credential or credential fingerprint
is persisted. Admission waits, native reads and storage boundaries recheck access;
already committed historical snapshots remain subject to normal current-grant reads.

Successful acquisition of a readable empty or partial snapshot can complete the
job while source coverage remains `complete=false`. Missing setup, failed native
acquisition and entirely unreadable IIS files remain failed/unavailable. Job
execution success does not establish complete history, unique requests or health.
The current agent reads the first 1 MiB of each configured literal file and retains
up to 200 records per file; Logs Center scans at most 600. File growth and rotation
can omit recent events. Repeated snapshots are non-additive evidence.

Private storage uses existing warning/error projection, 90-day event retention,
2 MiB payload bound and collection caps per kind (80 per actor,1000 per Portal).
These caps can displace another source's older snapshot. The owning job is locked and
its running lease, owner, expiry and cancellation state are checked in the same
transaction before and after saving. Job locks precede monitoring admission locks.
Only bounded transaction completion is shielded; reads and collection work remain
cancellable. Cancellation before commit withholds stale publication. Evidence
already committed before cancellation may remain historical; later results are
withheld rather than promising to erase that evidence.

Local proof includes migrated real worker/API collections and private rereads,
local-only zero Portal contact, mixed remote verification, exact grant/source and
credential replacement, current-trace exclusion before the bound, readable-empty
versus unavailable IIS outcomes, schedules/restarts and precommit cancellation or
lease loss. Existing remote collectors and interactive readers must pass their
regressions. No live Portal/agent contact, deployment, native file modification or
host setting changes are authorized by this implementation work. Mounted visual
acceptance and live/native compatibility are not established by these tests.

## Local verification — 2026-10-09

The final owner gate passed 240 tests in 46.07s; independent source review and the
corrected gate passed 240 in 46.19s, with Ruff and 14-file formatting clear. These
include the existing remote collectors, Logs Center, private storage/history,
operation traces and owned service preview regressions.

The first independent run found an existing deadline test assumed the first
snapshot committed within 0.2s. The corrected test arms and expires a real timeout
only when the second held source is reached, after the first commit. It asserts
actual expiry and retained incomplete evidence; production deadlines are unchanged.

Actual worker cancellation during Console SQL and collection insertion released
the checked-out pool and withheld pending evidence; a following job succeeded.
No speculative global database or Console reader transaction change was needed.
The broader backend gate passed 2,206 tests in259.66s, with13 environment skips,
one existing Starlette/httpx TestClient warning, Ruff and247-fileformat clear.
Its final success sentinel was observed. This is local regression proof;
full-roadmap verification and shared-environment security approval remain owed.
