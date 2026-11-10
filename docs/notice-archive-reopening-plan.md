# Private notice archive and capacity reopening

CURRENT2026-10-25: bounded notice archive/reopening is implemented/local-green;
see notice-archive-implementation.md for387backend/465frontend proof and exact
limits.100 RECENT plus1000archived/owner/family, monotonic lifetime<=1100 and
unchanged10000physical/global/family replace the earlier100lifetime/no-archive
boundary below. Original payloads/dedupe/recovery remain. This earlier checkpoint/
design and its proof are retained historically; no independent/native/mounted/
full-product acceptance is inferred.

DESIGN ONLY for ARCHIVE, CODEX DIRECT2026-10-25. The separate job-request
nonblocking prerequisite is implemented/local-green under job-request-nonblocking.md
(361focused backend/454frontend, independent/mounted acceptance pending). No notice archive/reopening migration, API/UI,
new positive capacity or archive proof is implemented here. Preserve all saved health/
job/certificate notice/request/maintenance/incidents checkpoints and denials.

Actual source: JobNoticeRepository.counts/available/for_job/page/save and
JobAttemptService.register/require_request; CertificateNoticeRepository.counts/
duplicate/page/save and request recovery; current policy DTOs, MaintenanceService
adapters, schema0026 and its prior0025 duty preflight. Both notice families currently
have100 lifetime positives/owner and10000global, no archive. Job originals are
now bounded NONBLOCKING1250/owner/12500global with receipt-lifetime claims;
certificate originals are bounded NONBLOCKING125/owner/12500global.

The earlier hard100 job recording gate has been replaced as a separate
prerequisite. Preserve its once-only receipt-lifetime claims and NONBLOCKING
optional originals while implementing archive. Existing accepted originals still
refuse replay even without a new claim; no backfill guess, deletion/reset,
automatic resend or inference from absence. Preserve old payloads and exact
positive recovery through source/receipt cleanup/new sign-in.

Archive must be explicit owned selection -> meaningful preview -> literaltrue ->
apply once -> receipt/exact audit/recheck, current/final admission/session/revision/
source/clock witness, durable Unknown recovery and bounded20-position selection.
Retain immutable original notice payloads, exact IDs/positive/request recovery,
dedupe keys/unique owner+job mapping and latest processed context used by policy/
maintenance. Archiving is neither health recovery, safe deletion nor backup.
Never drop archived notices from duplicate lookup.

Separate recent capacity from monotonic business revisions. Existing DTOs/UI
assume revision<=100 and sometimes revision<=notice_count; changing a raw count
to a recent count would regress authority. Establish explicit recent/archived
counts and a monotonic revision from retained immutable positives before fixing
the transport. Update old-client bounds honestly; never rewrite old proposals,
reset counters, weaken result binding or strand existing maintenance cancellation.

Proposed bounded first reopening:100 recent plus<=1000 archived per owner/family,
while preserving the10000 PHYSICAL positive limit per family across recent AND
archived rows. Global physical exhaustion still refuses new notices; owner archive
does not imply infinite/global capacity.1000 is a proposed archive bound, not code.
At most20000 new archive actions globally follows from the two10000 physical
notice duties if each action moves at least one distinct previously recent notice.
Recompute total receipt/claim/journal duties BEFORE fixing these caps (earlier
263000 shared duties would become at most283000 with this proposed20000 component;
pending1000/8owner is already shared, never add it twice).

The job original-history bound1250/owner/12500global is now NONBLOCKING,
above the proposed1100 possible future owner positives. This does not implement
those positives or complete historical coverage. Certificate125 history is already
nonblocking but incomplete; decide whether to expand it without claiming backfill. Do not silently reuse health
archive journal/global limits for the two notice namespaces. Existing maintenance
recording/scheduling limits and cancellation remain independent of archive space.

Minimal next manifest, to preflight exact names before edits: current job/cert
notice models/stores/services/attempt recovery and maintenance adapters for reads;
new notice_archive_models.py/notice_archive_store.py/notice_archives.py and new
job receipt-claim code if needed, schema and migration after0025 with unchanged
prior preflight before first DDL; fixed namespace/API/closed DTO, isolated real-ASGI/
migrated-SQLite/source-pruning/cap/race/lease/clock/cancellation tests and approved
runner; existing-lazy-Alerts explicit archive selection/preview/audit/recovery
contracts/controllers/small UI/tests; feature/continuation/roadmap/status/security/
DESIGN. Count/preservation fixtures are not public lifecycles. No protected
test_config.py SOURCE, excluded runtime/customer/credentials/browser/session data,
outside source/skills, native/live calls/mutations, external send, browser/server
launch, Claude/subagent/paid usage or denied commit/source/effect-removal retry.
Native/mounted/independent/optional PostgreSQL/consolidated/product acceptance
remains separate; missing live setup does not block local work.
