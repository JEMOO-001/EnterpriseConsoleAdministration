# Queued Phase A: governed Data Store validation and machine evidence

Dispatch only after federation validation is reviewed, independently verified and
saved. NEW read-only Claude task session, exact Opus5.5 High. The human resumed the
full remaining contract without per-step gates. Broad task-necessary source boundary
is approved in claude-remaining-roadmap-source-scope.md; every exclusion/denial persists.
Claude owns implementation/tests/runners/feature docs after Codex's internal Phase B
decision. Codex guides/challenges/reviews/verifies and maintains controller records.

## Actual missing behavior and native facts

Current inventory/data_stores.py makes six fixed findItems reads, projects only
registration metadata and explicitly says connectivity is unknown. No native Data
Store validation or machine-role health result is implemented there. Existing
gateway DNS/TCP/TLS, SQL Server monitoring and accepted host/platform/federation
behavior are not tasks to redo. SQL Server is the monitored enterprise database;
ArcGIS managed Data Store internals are a separate source, not a new user DB choice.

Codex checked these public primary sources on2026-10-21:
- https://developers.arcgis.com/rest/enterprise-administration/server/validateallitems/
  POST data/validateAllDataItems, introduced10.1; checks accessibility of every
  registered path/connection from site nodes, documented example status success.
  One request may cause native fanout. It doesn't supply per-machine role evidence.
- https://developers.arcgis.com/rest/enterprise-administration/server/validatedatastore/
  POST data/items/enterpriseDatabases/{datastoreItem}/machines/{machine}/validate;
  also documented nosqlDatabases examples for tile-cache/spatiotemporal stores.
  The bounded allowlist can include reported machine name, role, status and health;
  URLs/IPs, storage paths, connection strings and other raw fields must not escape.
- https://enterprise.arcgis.com/en/portal/11.4/administer/windows/data-store-function-reference.htm
  Hosting Server Administrator Directory is the Windows11.4 boundary; relational
  primary/standby roles differ from clustered store membership. Do not transplant
  Kubernetes-only endpoints or assert support for every type from these examples.

No real target was contacted and docs do not prove native11.4 acceptance. These are
POST operations causing Server/Data Store work, not automatic inventory GETs. No
configuration edit, start/stop/makePrimary/remove/register/delete or direct DB call.

## Read-only architecture/design assignment

Compare two concrete operator workflows and evidence sources: explicit configured-
site validate-all (with native fanout shown truthfully) and selected current managed
Data Store/machine validation (with exact trustworthy selection/discovery semantics).
Identify documented source for item/machine identifiers WITHOUT persisting/echoing
secret-bearing item JSON, connectionStrings or discovered URLs as contact authority.
Use configured Server root and its own fresh scoped credential only. Show actual
source paths and native contract gaps rather than inventing GET status resources.

Return a minimal useful end-to-end design, potentially both fixed operations if
they share a justified admission/action boundary. Default disabled controls, explicit
backend enable/grant, fresh current native authority, actor/source/session/CSRF
checks, preview of exact scope/POST/cost/limits, separate operator confirmation and
single-use apply are mandatory. Read-only inventory must never trigger them.
Reuse existing trace/storage/audit/session/transport boundaries. Compare reuse of
logging admission with a narrowly separated authority primitive versus keeping a
cohesive independent service; do not make a generic future control framework or
silently impose logging-recovery credentials on validation. Preserve logging proofs.

Define durable pre-dispatch claim/audit, no double-click/concurrent replay, timeouts/
signout/crash/unknown settlement, private status reads, retention, safe fixed errors
and strict response projection. Native POST token must stay in the form body. No
automatic retry, redirect, fallback, schedule or unattended recovery POST. Console
cancellation does not kill remote work. A read-only recheck cannot prove an unknown
validation finished when native API has no result handle. Don't add a fake recovery
or snapshot rollback for an operation that changes no recoverable configuration.
New explicit rerun must have fresh preview/consent and must not masquerade as a read.

Keep per-source refusal, missing, duplicate/malformed/unsupported/over-cap evidence
unknown; reported machine health/role/status are source facts with scope, never a
global topology, replication, failover-readiness or database connectivity guarantee.
Avoid returning private machine paths/addresses. Old inventory snapshots remain
readable; new action evidence is private and cannot replace current admission.

UI should let an operator browse known configured sites/available data registrations
by understandable names, choose, preview, confirm, inspect saved outcome/trace and
understand uncertainty, with small existing-design components. No required pasted
native ID, raw JSON builder, hidden native contacts on mount, or placeholder screen.

Return alternatives, chosen contract, exact minimal new/changed files, schema and
bounded gate plan, meaningful actual API/storage/client/authority/CSRF/concurrency/
privacy/timeout/retention tests, and frontend request/state integration tests. No
test padding, source-string assertions, weakening old tests or dependency install.
Stop for Codex's INTERNAL implementation decision, not another human step approval.

## Minimal read manifest (Phase A only; no shell or writes)

Guidance: AGENTS.md, this brief, approved source boundary, development guidance,
Security-Checks relevant1/2/3/4/5/14/15/16/19, DESIGN inventory/forms/dialogs/status
tokens; full-spec2.4,3.3layer3,6.1,10,13; current roadmap/status only for scope.

Backend read-only: inventory/{data_stores,federation,registry,targets,models,run,
client,credentials,service,snapshots}.py; monitoring/{sources,log_debug_service,
log_debug_identity,log_debug_native_authority,log_debug_authority,log_debug_writer,
log_debug_api_models,log_debug_records,log_debug_repository,log_debug_store,
log_debug_status}.py; api/{inventory,log_debug,dependencies,operations}.py and direct
existing session/CSRF dependencies; auth/{store,connections}.py; operations/{catalog,
records,policy,runtime,traces,trace_store}.py; core/config.py, main.py, storage/{schema,
database}.py and migration declarations needed to mirror a new isolated table.
No actual DB/environment/protected test_config.py or arbitrary source-tree scan.

Synthetic tests: test_inventory*.py excluding any protected files, operations_support.py,
test_log_debug_api.py,test_log_debug_native_authority.py,test_log_debug_service.py,
test_log_debug_writer.py,test_log_debug_storage.py; narrow fixtures imported by these
only if necessary. scripts/backend.py and backend/pyproject.toml for existing gates.

Frontend read-only: api/{inventory,log-debug,session}.ts where present; actual inventory
page/resource components, existing logging-action components/workflow/client/request
tests and shared authenticated request/cache purge helpers; App.tsx; package.json,
tsconfig/vite declarations only if needed. Use actual file discovery scoped to these
feature directories; don't assume a filename exists or read node_modules/builds.

No .runtime artifacts or denied access workaround. No real.env/secrets/credentials/
license/customer/native exports/runtime/databases/logs/browser/session/profile/auth/
ignored/outside-workspace data, test_config.py, .git internal reads or nested agent/CLI.
No stage/commit, real Portal/Server/DataStore/SQL/host/registry contact or mutation,
deployment, host/security/service changes, browser/server/fixture start, notifications
or API-key/paid/reset/extra-credit/model substitution. No commands or edits in Phase A.
Report only through owned stdout, never runtime artifact recovery.
