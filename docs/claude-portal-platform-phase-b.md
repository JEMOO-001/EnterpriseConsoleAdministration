# Portal platform: internal Phase B decision and implementation assignment

Resume SAME session3a48b18b-4c83-4961-b959-2e9217ac8500, exact Opus5.5 High,
normal scoped implementation profile. Phase A85367 stopped at its turn cap;
read-only closeout38252 completed exit0 with a complete design. Codex independently
inspected the relevant transport, collector, storage, route/session dependency,
generic DTOs/UI and existing budget assertions. No human progression gate; the
remaining-work source boundary is APPROVED. Claude writes all code/tests/runner/
feature docs; Codex guides/reviews/verifies and writes controller records only.

## Accepted design, with corrections below

Use alternative A: extend generic inventory categories with indexes/licenses,
cohesive PortalPlatformInventory and safe string facts, existing private full
snapshots/collector, one /platform inventory page and existing small table/details.
No new public API, scheduler, dependency, CSS/assets or migration is justified.
Alternative B was rejected for duplication/extra integration, NOT because every
separate endpoint necessarily requires a migration; that categorical claim was
too strong. Explain this accurately in the final report.

## 1. Deliberate collection priority: prevent perpetual starvation

Do not put these two reads last. Run the fixed platform reads FIRST inside the
EXISTING90-second try, then the unchanged machine/federation/gateway sequence.
Register both pending catalogs before the try so timeout or admission/resource
exhaustion always leaves honest uninspected coverage. Keep120 requests,300 total
resources,90 seconds,12-second native request deadline and collector110-second
outer timeout; no reserved-budget framework or hidden extra calls.

This deliberately prioritizes two global low-fanout observations and costs two
slots/time within the existing discovery budget. Document the tradeoff: later
discovery can have less capacity, while completed old evidence is preserved.
The existing request-bound fixture in test_inventory_bounds.py may change ONLY
MAX_REQUESTS11 to13 and its matching exact-count assertion, to include the two
new real requests and keep all old completed-service/catalog/no-enrichment
assertions. This is a deliberate new request cost, not permission to remove or
weaken a previous outcome assertion. The deadline test must remain effective.
Add realistic synthetic defaults in EnterprisePortal for both fixed resources.

Pending means "not inspected or did not finish within this collection", not a
fabricated exact explanation for timeout versus request/resource exhaustion.
Update a catalog incrementally BEFORE resource adds so partial exhaustion cannot
leave a previously completed source falsely marked wholly uninspected. Do not
claim a catalog complete while some admitted facts/rows remain unknown/omitted.

## 2. Fixed native sources and independent strict projection

GET only, fixed configured Portal via CollectionRun/InventoryClient:
portaladmin/system/indexer/status and portaladmin/license (singular), f=json only.
No extra native lookups, no reindex/mismatch/import/populate/release/validate/
update/POST, and no response-derived connection authority. Existing credentials,
current/final checks, gates, error/498/499 handling, TLS/no redirects/no retry,
2MiB/12s bounds must remain. Keep all public health unknown for this feature.

Codex verified the primary Esri pages linked in the original brief: syncStatus is
TOP LEVEL and independent boolean. Exact license count fields:
- top-level currentRegisteredMembers,maximumRegisteredMembers,version;
- userTypes: id,expiration,currentRegisteredMembers,maximumRegisteredMembers;
- appBundles/apps/extensions: id,expiration,maximumRegisteredMembers;
- portalCapabilities: id,expiration only.
Drop itemId and every other field, including License Manager information (not
returned by documented11.4). These are schema facts, not real target acceptance.

Index projection corrections:
- Admit ONLY three documented names users/groups/search. Unknown names must NOT
  become arbitrary new resources/labels. Skip unknown rows and mark scope incomplete.
- Counts strict type(int),0..10**12, true0 preserved. Show a count difference only
  when BOTH counts known, computed as exact signed integer text. Invalid count
  makes that selected evidence and catalog incomplete while its valid sibling stays.
- Duplicate expected name: withhold ALL conflicting counts for that name, fixed
  duplicate reason, preserve valid independent expected rows. Missing name unknown.
- Do not trust a truncated prefix as unique: if indexes exceeds the16-row safety
  cap, withhold the index-row set/mark limited; an unseen duplicate can contradict
  a prefix. No unbounded processing or new arbitrary-name path.
- The top-level boolean syncStatus may survive invalid/missing/oversized indexes
  independently. Avoid lists=("indexes",) if it would discard that valid separate
  fact; separate transport-object validity from per-field projection validity.
- No derived overall synchronization/health/cause/reindex verdict. Catalog count
  clearly means distinct safely admitted reported index rows; missing/duplicate
  placeholders and the sync-summary resource do not inflate it.

License projection corrections:
- Members+version resource and scoped individual entitlements. Bound safe IDs
  (your80-character lexical policy is acceptable), numeric fields0..10_000_000.
  Exact full-match validation, no trimming/coercion into a new identity; invalid
  version/count is fixed Unknown without erasing independent valid fields.
- Five groups independently validated.24 rows/group and64 entitlements total are
  acceptable explicit display bounds. If a group exceeds24, withhold that ENTIRE
  group's rows rather than trusting a possibly contradicted prefix. Preserve valid
  independent groups. Detect duplicate(group,id) across each fully bounded group
  BEFORE emitting its rows. Withhold all duplicates; don't arbitrarily choose one.
- Record missing/invalid/oversized/duplicate/omitted group evidence in bounded
  fixed facts/catalog notes so absence is not presented as an empty valid group.
  Top-level extra keys and all unapproved row fields are dropped.
- Catalog completeness is within the selected projection only: all five arrays,
  required selected fields and admitted rows must be valid/unique/untruncated; no
  unknown expiry/count may silently count as complete. Health always remains unknown.
- No earliest-expiry aggregate or Portal/entitlement usability/capacity verdict.

Expiration: your explicit2000-01-01..2200-01-01 UTC display policy is acceptable as
a CONSERVATIVE CONSOLE POLICY, not Esri's documented validity range. A positive
strict integer inside it is interpreted as milliseconds based on the documented
11.4 example1761091200000 (unit inference, native acceptance pending). Out-of-policy,
missing, zero/negative, seconds-sized, float/bool/string values are Unknown; never
invent never-expiring/perpetual semantics. Use exact integer date arithmetic, not
binary-floating timestamp conversion. Preserve actual milliseconds. Optional
30-day date-relative facts must name the Console read-start timestamp as reference,
define exact equality/30-day boundaries and remain snapshot facts, not health or
grace-period/enforcement assertions. Don't add alerts/control here.

## 3. Authority, saved reports, user-visible behavior

Use current native identity and final session fences.498/499 ends the session and
withholds results/snapshot; scoped403/404/redirect/malformed/timeout stays unknown
for that source and preserves other evidence. Never reuse browser credentials for
the unattended collector. Test actual route, final signout and collector path.

Interactive save's lack of pre-storage confirm is pre-existing: final dependency
withholds the response, while an actor-owned row may already be committed. State
that practical limit honestly; do NOT claim no saved row after any in-flight
signout or widen this feature into a transaction/session redesign. Confirm collector
uses its separate configured identity and before/after-save checks.

Existing old-category snapshots must still load, with private retention30days/
20peractor/1000perPortal and512KiB storage bound. Document older-version reader
downgrade limitations without deleting existing data. Do not assert a worst-case
whole-report size from just the new rows; enforce/test actual bounds.

Frontend /platform reuses InventoryPage and query keys, exact cancellation and
private purge. Add one nav/layout/section entry, current read-only capability text.
For a saved report with no platform catalogs, say observations "were not included
in this saved inspection" and invite a fresh explicit inspection; don't infer it
predates the feature. Keep this message limited to the relevant section and retain
empty valid catalogs versus missing/failed checks. No new fetch/parser/JSX test
framework solely for navigation. Existing full frontend tests/types/build plus
meaningful API contracts are appropriate; mounted keyboard/layout proof is pending.

## Paths, tests and gates

Approved task-specific manifest from original brief plus actual source corrections:
backend/app/inventory/{platform(new),models,service,run,projection,client,snapshots,
collector}.py; APIinventory/dependencies/authconnections READ ONLY for authority;
backend/tests/{test_inventory,test_inventory_bounds,test_inventory_client,
test_inventory_platform(new)}.py plus necessary synthetic operations/collector
helpers/tests identified narrowly; scripts/backend.py. Frontend api/inventory.ts,
App.tsx, config/sections.ts, InventoryPage/InventoryLayout and relevant table/detail
files; frontend/package.json/build declarations READ ONLY. Feature docs:
docs/portal-platform-observations.md(new), inventory-increment/acceptance, DESIGN
relevant inventory section and a scoped appended Security-Checks entry. No edits
to controller/continuation/review/roadmap/status records or accepted host code/tests.
Report exact extra task-necessary paths before broadening a read.

Meaningful regressions: real fixed two GETs and trusted target/f=json/trace count;
strict0/invalid counts and independent sync, missing/unknown/duplicate/oversized
index arrays (including duplicate beyond cap); five independent license groups,
exact dates/boundaries/unsupported values and counts/ID/duplicate/cap cases; all raw
private sentinels absent from response/storage/logs; scoped refusals and498/499;
request/deadline/resource limits preserve earlier completed evidence and explicit
uninspected catalogs; private retained reopen/expiry/old snapshots; actual backend
collector; held in-flight signout with bounded release/settlement. Inspect changed
existing tests fully; don't pad counts or add implementation-mirroring tests.

Check actual scripts/backend.py argument/subcommand definitions before invoking.
Add smallest inventory check slice if absent: scope productionlint/format to changed
modules while testing inventory client, route, bounds, collector and snapshots
regressions. Use fixed python scripts/backend.py check --slice inventory once
defined, through installed lean-ctx CLI; no direct .venv/Ruff/Python-c workaround.
Frontend npm test, npm run lint, npm run format:check, npm run build. No overlapping
checks, fullbackend run, fixture/browser/server start or dependency install.
Freeze code/tests/runner after gates for Codex review/independent checks; final
report must include exact existing-test deltas, commands/results/timings/warnings,
source-derived design changes and pending native/mounted/full-product acceptance.

Never read .runtime artifacts, real.env/secrets/credentials/license/customer/runtime/
database/log/browser/session/profile/auth/ignored/outside-workspace data or protected
test_config.py. No prior-denial retry/workaround, stage/commit, nested agent/CLI,
actual registry/host/Portal/SQL connection/mutation, deployment/host/security change,
notification or API-key/paid/reset/credit/model fallback. Return COMPLETE final
report directly through the authorized owned process stdout, no artifact read.
