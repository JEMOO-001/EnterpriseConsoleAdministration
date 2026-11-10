# Saved gateway certificate expiry evidence — next source preflight

CURRENT2026-10-25 04:19UTC: the bounded storage/API/UI evidence reader is now locally
implemented/green by CODEX directly. Final contract/manifest/proof/limits are in
alerts-saved-certificate-evidence.md. Original DESIGN ONLY text below is historical;
notification/rule/dedupe/maintenance/save is still DESIGN ONLY in the separate
alerts-certificate-notice-plan.md. No independent/native acceptance claimed.

DESIGN ONLY, CODEX DIRECT, NO CLAUDE2026-10-25. No certificate alert reader,
notification rule, schema/API/UI or corresponding proof is implemented here.

Source inspected: backend/app/inventory/models.py, service.py, collector.py,
snapshots.py, certificate_expiry.py and gateway_certificate.py. InventoryCollector
saves an owned projected InventoryReport through SnapshotService, then places only
InventoryJobResult(snapshot_id/checked_at/resource count/limited/request count) in
the enterprise_inventory job result. The job result is NOT the full report.
SnapshotRepository caps20/owner,1000/Portal and30days; it currently exposes only
latest(), which must not be used to substitute for an exact selected job link.

Next bounded implementation candidate is an explicit owned storage-only evidence
reader before any new notification rule. Establish exact job->snapshot row->report
identity/owner/Portal/times/counts. Both rows and report actor/Portal must agree;
source retention/missing/foreign/unlinked/corrupt/oversized/future evidence stays
Unknown. Do not collect inventory, read a backend credential, use another actor's
snapshot, fall back to latest, extend activity or imply deployment configuration
authorizes native execution. Missing live credentials do not block synthetic work.

Use only gateway resources with the exact observation source
network/configured-gateway/tls-certificate and allowlisted projected facts TLS valid
from / TLS valid until. Existing certificate_evidence retains dates only after a
verified handshake and coherent dates at its read time. Expiry thresholds are exact:
positive remaining validity below7days is critical; below30days is warning;30days+
normal. No14day branch currently exists. None of this proves current TLS trust,
chain/revocation/rotation, all certificates or whole-system health. Missing or
limited configuration remains incomplete; a valid independent positive can remain.

Never recompute an old observation as a new current certificate verdict. Bind
historical classification to observation.checked_at and the strict original dates;
define and disclose freshness limits before a later notification can consume it.
Do not expose raw report/response/message/secret/certificate bodies; project only
task-necessary bounded fixed evidence. Keep report512KiB, collection300resource and
explicit20-position page bounds, continuation/corruption flags and inspection caps
honest. Verify actual resource-key/target production and JSON structural bounds
before choosing the final wire contract. No guessing collector or snapshot layout.

Minimal first implementation/read manifest: inventory/models.py, collector.py,
snapshots.py, service.py, gateway_certificate.py/certificate_expiry.py/gateways.py;
operations/job_store.py and records.py for owner/terminal job identity; existing
alerts/job_failure_store.py and job_failures.py as bounded read guidance; new
feature models/service/repository and fixed API route only after exact design;
new isolated synthetic jobs/snapshots ASGI tests and fixed approved runner; small
frontend contract/API/reader/controller/tests inside existing lazy Alerts route;
feature/continuation/roadmap/status/security/DESIGN docs. No protected test_config.py
SOURCE, excluded runtime/customer/credential/browser/session data, outside source,
live/native call, external send, browser/server launch, Claude/subagent or paid
usage. No source approval repetition inside the human-approved project boundary.

## Exact producer constraints verified during incident closeout

GatewayInspector emits category gateways, key gateway:{target.key}, target equal
to the configured target key. It appends distinct DNS/TLS/certificate sources;
DNS failure can return before the certificate observation exists. A completed
unverified TLS attempt emits CERTIFICATE_NOT_OBSERVED; it is not an expiry result.
Positive certificate facts require availability observed, coherent start<=read<end,
and exact failure/health/band agreement from certificate_evidence. Classification
belongs to certificate observation.checked_at, which can be later than the overall
report.checked_at; do not require equality or compare it only to report start.

InventoryCollector saves the snapshot before returning succeeded JobOutcome.
Cancelled/failed/interrupted jobs can therefore leave a snapshot without a
completed positive job link. Never scan another latest row to repair that link.
The exact selected succeeded enterprise_inventory job, its JSON InventoryJobResult,
snapshot row ID/owner/time and projected report must all agree; report resource
count/limited/request_count must match the stored job result. Enforce chronology
against terminal job timing, not invented timestamp equality.

InventoryReport/InventoryJobResult currently use ordinary Pydantic models with
unbounded lists/facts and coercing defaults. Model validation alone does not
establish the reader's structural/type safety. Bound serialized bytes BEFORE
parsing, impose exact bool/integer/string/time/list/object limits and duplicate
resource/source handling, and project allowlisted values only. Do not expose
Observation.message or unrelated facts, certificate bodies, target URLs or raw
job result. Existing SnapshotRepository.latest() does not validate row ID/report
ID/owner equivalence and is deliberately unsuitable for this exact-link reader.

This additional source preflight changes only this design document. No certificate
reader, endpoint, UI, schema, notification, native execution or proof is added.

A later private expiry notification needs separate actual dedupe/capacity/
maintenance/preview/literal confirmation/save/recheck/durable positive+unknown
recovery design, current/final authority and supported recovery duties. The
existing job failure notice is not automatically a certificate alert. More alert
sources/scheduling/synthetic delivery adapters and broader6–13 remain unfinished.
