# Portal platform observations: indexer counts and license entitlements

This bounded slice adds two read-only Portal observations to Enterprise inventory. It
does not complete platform monitoring, alerts, thresholds or administration. The
[full specification](Data%20About%20Idea/enterprise-console-full-spec.md), the
[inventory acceptance contract](inventory-acceptance.md) and
[inventory implementation evidence](inventory-increment.md) remain authoritative.

## Operator workflow

Sign in, open **Portal platform** under Enterprise inventory and select **Inspect
environment**. The same single inspection updates every inventory section and saves
one private snapshot. A route visit reads the latest saved snapshot without contacting
Portal. A saved snapshot without these catalogs says so and invites a fresh inspection.
Each index and entitlement row has safe facts and its own observation; catalog coverage
is shown separately from health.

The sibling inventory routes render the same `InventoryPage` type at the same position
under the layout's `Outlet`, so React would otherwise keep its local filter state across
sections. Each section's page element therefore has a stable distinct key (`services`,
`machines`, `datastores`, `gateways`, `certificates`, `platform`): the resource filter
starts empty when a section opens and is kept while typing within one section. Query
keys, private purge, the cached latest snapshot and explicit inspection are unchanged.
This argument rests on source review, types and the build only; mounted navigation,
keyboard and layout behaviour remain pending.

## Fixed sources

| Resource | Native GET (configured Portal, `f=json` only) | Introduced | Privilege |
|---|---|---|---|
| Index status | `portaladmin/system/indexer/status` | 10.2.2 | Security and Infrastructure |
| License | `portaladmin/license` (singular) | 10.7 | Add or Manage Licenses |

Sources: [Esri: Indexer Status](https://developers.arcgis.com/rest/enterprise-administration/portal/indexer-status/),
[Esri: License](https://developers.arcgis.com/rest/enterprise-administration/portal/license/).
The specification's `system/indexer` and `system/licenses` paths are replaced by these
documented resources; no guessed path or obsolete License Manager endpoint is used.
These are documentation facts, not verified responses from the real 11.4 target.

Both reads use the existing `CollectionRun`/`InventoryClient` path: the session's live
Portal credential, current/final session checks, the shared outbound gate, verified TLS,
no redirects or retries, a 12-second request deadline and a 2 MiB body bound. These two
reads add no reindex, mismatch lookup, import, populate, release, update, validate, other
POST or control, and no response value becomes connection authority. The rest of the
inspection keeps its existing, separately governed federated server-token exchange.
A 498/499 token rejection ends the session and withholds the report and snapshot.
Scoped 401/403/404, redirects, malformed bodies and timeouts leave only that source
unavailable; other evidence is preserved.

## Collection priority and bounds

The two reads run first inside the existing 90-second inspection, before the unchanged
machine, federation and gateway sequence. They are global, low-fanout observations that
wide discovery would otherwise always starve. The tradeoff is deliberate: they use two of
the existing 120 checks and up to 69 of the 300 resources (3 index rows, one sync summary,
one license summary and at most 64 entitlements), so later discovery can have less
capacity. No budget, deadline or collector timeout changed.

Both catalogs are registered as "not inspected, or did not finish within this collection"
before the inspection starts. A timeout or exhausted bound therefore leaves explicit
uninspected coverage rather than a missing section; the note does not claim which bound
stopped it. Each completed read records its observation before any row is retained, so an
interrupted projection keeps that read and its admitted rows, and is never marked complete.

## Index projection

- Only the documented 11.4 names `users`, `groups` and `search` are admitted. Other names
  are skipped (never labelled) and make the catalog incomplete.
- `databaseCount` and `indexCount` must be real integers from 0 to 10^12. Booleans, floats,
  text, negative and larger values are Unknown; a real 0 is kept. An invalid count does not
  erase its valid sibling. A signed difference and Equal/Different appear only when both
  counts are known.
- A missing documented name is "Not reported". A name reported more than once withholds all
  of its counts. More than 16 rows withholds every row and marks the inspection limited,
  because an unseen duplicate could contradict any prefix.
- Top-level `syncStatus` is shown only when it is a real boolean, on its own resource, and
  survives a missing, invalid or oversized index list.
- Count differences can reflect indexing in progress or a problem. No cause, reindex need,
  search correctness, overall synchronization or health is derived. All health is unknown.
- Catalog count is the number of distinct admitted documented rows; placeholders and the
  sync summary do not count.

## License projection

- Summary: `currentRegisteredMembers`, `maximumRegisteredMembers` (integers 0 to
  10,000,000) and `version` (dotted numeric text). Each invalid field is Unknown on its own.
- Groups, each validated independently: `userTypes` (`currentRegisteredMembers`,
  `maximumRegisteredMembers`); `appBundles`, `apps`, `extensions`
  (`maximumRegisteredMembers`); `portalCapabilities` (none). Every entitlement keeps
  `id` and `expiration`; `itemId` and every other field are dropped.
- IDs must fully match `[A-Za-z0-9][A-Za-z0-9:_.-]{0,79}`; nothing is trimmed or coerced.
  Duplicate IDs within a group are all withheld. A group over 24 entries, or one that would
  exceed 64 shown entitlements, is withheld whole and marks the inspection limited.
- The summary records each group as shown, reported empty, not reported, not a list,
  over its bound, or with invalid/duplicate entries withheld, so absence is not an empty
  valid group.
- No earliest-expiry aggregate, capacity, Portal usability or entitlement usability verdict
  is derived. All health is unknown.

## Expiration policy

Esri documents `expiration` as epoch time. The Console reads it as epoch **milliseconds**,
an inference from the documented 11.4 example `1761091200000` (2025-10-22T00:00:00Z);
native acceptance is pending. As a conservative Console display policy, not an Esri range,
only real integers from 2000-01-01 to 2200-01-01 UTC inclusive become dates, computed with
exact integer arithmetic; the original milliseconds are kept. Zero, negative, seconds-sized,
fractional, boolean, text and out-of-policy values are "Unknown (unsupported value)"; a
missing value is "Unknown (not reported)". No perpetual or never-expiring meaning is given.

Each date is compared with the Console read start (shown as the summary reference):
before it; at or within 30 days after it (inclusive at both ends); or more than 30 days
after. This is a snapshot fact, not health, an alert, a grace period or enforcement.

## Storage and compatibility

Rows are saved inside the existing private inventory snapshot: exact actor and Portal,
20 per actor, 1000 per Portal, 30 days, 512 KiB per report. No migration occurred. Saved
reports from earlier versions still open. A Console version older than this slice can be
unable to read a snapshot containing the new categories. Saving a newer compatible report
does not overwrite retained rows; only the existing caps (20 per actor, 1000 per Portal)
and 30-day age pruning remove them. No data deletion or downgrade was authorized or
performed. The interactive route saves before its final
session check withholds the response: a sign-out during the final save can leave an
actor-owned row even though the response is withheld (an existing inventory limit). The
backend collector uses its own configured identity and confirms it before and after saving.

## Verification and pending acceptance

44 new synthetic backend cases cover selected scoped regressions, not every input
combination:

- the two fixed GETs (order, host, method, `f=json`, session header, no other paths);
- six invalid index-count values, real 0 and negative differences; missing, duplicate,
  unknown and malformed index rows; an index list over 16 rows with a duplicate beyond
  the cap and a non-list index list, with `syncStatus` kept;
- the five license groups validated independently (invalid and duplicate IDs, not a
  list, 25 entries, missing, empty) and the 64-entitlement bound;
- 14 selected expiration values, including both policy edges, and four 30-day boundaries;
- private sentinels absent from responses, persisted storage and captured logs;
- scoped license refusals (HTTP 403, ArcGIS 403 body, 404, redirect, malformed body,
  timeout), HTTP 498 and ArcGIS 499 session rejection, and held sign-out;
- request, resource and deadline bounds; an older saved report; the backend collector.

The held sign-out test always releases the held read and settles its request task in
`finally` within bounded waits, cancelling it if still running; settlement is asserted
only after a passing body. A task that ignored cancellation would be reported, not
killed, and `asyncio.run` shutdown could still wait on it.

Author proof (Claude, through the lean-ctx CLI): the `inventory` backend slice passed 276
tests (18.79 s, then 18.22 s after review round 1), with Ruff and formatting clear;
frontend 235 tests, lint, format check, TypeScript and build passed.

Independent proof (Codex): the `inventory` slice through the lean-ctx CLI reached exit 0
with Ruff clear, 7 files already formatted and 276 passed in 18.35 s, no warnings
reported. Frontend `npm test` passed 235 with none failed, skipped or cancelled
(671.8126 ms); `npm run lint` reported no warnings or errors; `npm run format:check` was
clear; `npm run build` passed (main 492.09 kB, `UsageHistoryPage` 96.04 kB). The Git
whitespace check was clear. Codex reviewed and accepted the production source, tests,
existing-test and fixture changes, runner, UI and review round 1 rework.

Pending: real 11.4 responses, privileges and the millisecond unit on the target Portal;
mounted browser, navigation, keyboard and responsive proof; full consolidated backend
and product verification. Platform health, thresholds, alerts and administration remain
unimplemented.
