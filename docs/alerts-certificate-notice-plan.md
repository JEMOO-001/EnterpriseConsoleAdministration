# Saved certificate expiry notices — next bounded action design

CURRENT2026-10-25: bounded private certificate notices/own maintenance/positive and
Unknown recovery are now implemented/local-green by CODEX directly, with one
retained consent-effect lint warning. See alerts-certificate-notices.md for final
contract/manifest/actual proof/limits. Original DESIGN ONLY text below is historical;
notice archive/reopening remains DESIGN ONLY. No independent/native acceptance.

DESIGN ONLY, CODEX DIRECT2026-10-25. No certificate rule/save/maintenance/
deduplication/schema/notification workflow is implemented by this document.
The storage-only saved evidence reader is a separate capability.

Source-backed starting points: alerts/certificates.py/certificate_projection.py/
certificate_store.py; job_notice_models.py/job_notices.py; maintenance_models.py;
existing immutable ticket/claim/original-history patterns. The public evidence
read opens its own transaction: do NOT use that as the source witness for a later
save. Load exact owned selected job/snapshot and project again INSIDE the shared
admission transaction; full original/source/config/window/hash/final authority,
forward clock/expiry/freshness guards before and after save.

Proposed first action is an explicitly chosen gateway entry from one exact
succeeded inventory job, preview/literaltrue/apply once/recheck, private in-app
entry only. No automatic evaluation, collection, retry, external channel or
whole-health transition. Require coherent positive dates and strict original TLS
evidence, observed no more than30minutes before preview AND final apply. Define
7/14/30day notification thresholds separately from the existing reader's7/30day
producer bands. Use time remaining at the ORIGINAL observation; never claim an
old report is a current TLS check. A new fresh observation may show a threshold
crossing. Unknown/stale/missing/corrupt sources refuse the action without losing
an earlier unknown outcome.

Dates alone do not identify a certificate; configured target keys can be reused.
Do not dedupe on claimed certificate identity or assume a key permanently names
one host. Establish the exact stored Configured base fact with TrustedTarget
validation; hash the canonical observed configured base privately with owner,
target, validity window and threshold. Label this a validity-window/destination
dedupe key, not a certificate fingerprint. Never accept/fetch a submitted
destination, expose/store a raw URL in public notices or manufacture source
identity when its configuration fact is missing. Reader positives can remain
visible even when that stricter notice witness is unavailable.

A fixed separate private certificate maintenance policy across gateway notices
avoids arbitrary per-target policy growth. Reuse shared100schedules/policy/
10000global/1000heads/20000audit and explicit cancel at capacity; [start,end)
suppresses only the new in-app entry, preserving expiry evidence/audit. Existing
endpoint/job-kind windows must not silently suppress certificate notices.
A seventh fixed policy increases theoretical owner maintenance positives from
1200 to1400 while staying inside existing nonblocking1500/owner history; global
20000 maintenance positives/25000 history remain. Verify actual family DTOs,
receipt cleanup/admission/downgrade duties before fixing this transport.

Proposed notice capacity100/owner/10000global, no deletion/reset/archive in the
first slice, immutable dedupe row+proposal+outcome. No active health obligation to
settle. Bound new original-request recovery above positive duties, NONBLOCKING at
its history limit; no receipt-family bypass, automatic unlock/replay or absence/
noncommit inference. New notice positives add10000 to earlier253000 shared
receipt duties (proposed263000 including already-shared1000pending); validate the
exact cleanup/family budget before implementation. Maintenance cancellation must
remain possible at all notice/journal caps. Owner-only exact positive/request
recovery and explicit20-position history survive receipt/source cleanup/new
sign-in. Durable positive and Unknown are distinct.

Proposed minimal manifest: existing certificate reader/projection/repository,
job notice/maintenance/ticket/admission primitives for guidance, new cohesive
certificate notice models/store/service/maintenance/request-recovery modules,
new table migration after0024 with unchanged prior duty preflight before DDL;
fixed API route/closed DTO, synthetic real-ASGI/migrated-storage tests and approved
runner; small existing-lazy-Alerts picker/preview/history/recovery UI/contract/
controller/tests; feature/continuation/roadmap/status/security/DESIGN. Preflight
actual filenames before edits. No protected test_config.py SOURCE, excluded
runtime/customer/credential/browser/session data, outside source/skills, live
connection/mutation, external send, browser/server launch, Claude/subagent/paid
usage or denied commit retries. Missing live credentials do not block this local
work; mounted/native/independent/consolidated/product acceptance remains separate.
