# Enterprise inventory, health and private snapshots

This implements the bounded local workflows of roadmap step5. It does not establish
live authenticated Enterprise access, OS monitoring or production deployment. The full
specification and [acceptance contract](inventory-acceptance.md) remain authoritative.

## Operator workflow

Sign in, open an inventory section and select **Inspect environment**. One inspection
updates Servers & services (with [federation validation](federation-validation.md)),
Machines, Data stores, Gateways, Certificates and Portal
platform ([index and license observations](portal-platform-observations.md)). Each
resource has its own health, safe facts, source, time and request outcome. Catalog
visibility/completeness is separate. A denied catalog can preserve earlier observations.

Section navigation reads the latest private snapshot without another outbound inspection.
Account changes, sign-out or expiry clear private browser results. Backend restart ends
sessions but preserves snapshots. A collector result links to **latest**, which can be
newer than its recorded snapshot identifier.

## Explicit target configuration

Set backend-only `CONSOLE_INVENTORY_TARGETS` to a JSON list, for example:

```json
[
  {"key":"hosting","kind":"server","label":"Hosting site","public_url":"https://server.example/arcgis","admin_url":"https://server.example:6443/arcgis/admin"},
  {"key":"portal-gateway","kind":"gateway","label":"Portal gateway","public_url":"https://gateway.example/portal"}
]
```

These addresses are illustrative. At most50 unique keys are accepted. Servers require
both bases; gateways omit admin_url. HTTPS bases are canonical and bounded; credentials,
queries, fragments, encoded escapes and ambiguous paths are rejected. A Server's public
base must exactly match its reported federation registration before exchange/contact. Its
reported admin address must equal the configured admin_url, or the documented site base
derived from it by removing one terminal lowercase /admin when a context segment remains
(see [federation validation](federation-validation.md)). Requests always use the configured
bases; a reported address is only compared.
Discovery, browser input, machine URLs and redirects never extend trust. Internal hosts
require explicit configuration. Configure a trusted CA bundle when needed; TLS stays on.

Default `[]` still reads permitted Portal/federation evidence. Safe reported addresses
can be shown without becoming contact authority. Unconfigured Server/gateway checks stay
Unknown. Standalone Server authentication is outside this federation credential path.

## Unattended collection

Set all three together only on the backend:

- `CONSOLE_COLLECTOR_USERNAME`: exact owning Portal account.
- `CONSOLE_COLLECTOR_TOKEN`: separate backend Portal token.
- `CONSOLE_COLLECTOR_TOKEN_EXPIRES_AT`: timezone-aware ISO token expiry.

Leave all three unset when unavailable; an empty expiry is invalid. Partial configuration
fails validation. Only the owning account can queue/enable its inventory collector.
Every run checks Community Self for the exact username and enabled status before inventory.
Expired/rejected credentials stop work. No passwords are retained, tokens automatically
renewed or browser tokens saved for schedules.

`enterprise_inventory` uses the same production clients/service as interactive inspection,
saves a private snapshot and records actual requests. Definitions survive sign-out/restart;
execution requires the worker and valid separate credentials. A110-second outer budget
surrounds the90-second inspection/durable recording. Only repeatable reads/token exchange
are replayable within existing attempt/lease rules. Cancellation/expiry/checkpoints reject
lost work. A completed job does not claim healthy infrastructure.

## Supported11.4 sources and limits

The implementation uses resources documented before or at Enterprise11.4:

| Surface | Fixed resource | Meaning |
|---|---|---|
| Federation | Sharing portals/{portalId}/servers | Reported roles/functions/bases; not trust |
| Token exchange | Sharing generateToken with registered serverUrl | Separate Server token, not direct Portal-token reuse |
| Services | Server Admin services/folders, service/status and details | Runtime separate from configuration/pooling |
| Portal machines | portaladmin/machines and machines/status/{machine} | ArcGIS status, not OS metrics |
| Server machines | Server Admin machines/{machine}/status | ArcGIS configured/runtime state |
| Registration | Server Admin data/findItems with fixed ancestorPath | Registration, not connectivity validation |
| Portal certificates | security/sslCertificates or multi-machine machine-scoped catalog | Safe issuer/subject/date metadata |
| Server certificates | machines/{machine}/sslcertificates | Machine-scoped safe metadata |
| Public Server health | rest/info/healthcheck | Independent public endpoint response |
| Gateways | DNS/verifiedTLS socket to configured host/port | Console-host reachability, not IIS/proxy/LB internals |
| Portal indexes | portaladmin/system/indexer/status | Reported counts and syncStatus; no cause or health |
| Portal license | portaladmin/license | Reported entitlements and expirations; no usability verdict |
| Federation validation | portaladmin/federation/servers/{serverId}/validate, configured registrations only | Portal-reported status; not readiness, health or cause |

Epoch certificate dates precede11.4. Expired, not-yet-valid, within30-day expiry and missing
dates remain distinct; metadata validity does not prove deployed TLS trust. Gateway sockets
verify TLS and close after observation. No general scan occurs.

Inspection bounds:90 seconds,120 admitted checks,300 resources, four shared outbound slots,
12 seconds/request including admission/body/final span write, and2MiB JSON. The two
Portal platform reads run first and share these bounds (two checks, at most 69 resources);
their catalogs are pre-registered as uninspected so an interrupted run stays explicit.
Federation validation runs after the selected registration rows and before Server reads,
within a nested 30-second pass deadline (at most 10 checks and 10 resources), with its
catalog likewise pre-registered. Per-catalog
bounds/interruption remain explicit. Completed service runtime survives later metadata
timeout or request exhaustion. Data searches cover enterpriseDatabases, fileShares,
cloudStores, rasterStores, bigDataFileShares and arcgisdata; other roots are not inspected.
OS metrics, Data Store primary/standby and database connectivity require later sources.

## Storage and privacy

Revision0002_inventory_snapshots adds a snapshot table/index and inventory admission gate.
Apply with a migration account; grant runtime CRUD on the new table/read schema version,
without schema CREATE. See [storage setup](operations-increment.md). Development stays
single process because browser sessions are in memory.

Only projected DTOs are saved, at most512KiB/report, private to exact actor plus Portal.
Retention keeps20 per actor/1000 per Portal and expires after30 days. PostgreSQL writers
serialize before pruning caps; idle worker pruning/read cutoffs enforce age without new
inspection. No connection strings, encrypted credentials, private keys, raw upstream
JSON/errors or authorization headers are retained. Credential checks around persistence
roll back expiry observed before commit; ended browser sessions withhold late responses.

## Verification and pending live setup

Root full backend gate:618 passes/8 optional skips;52 focused passes after a folder-count
correction. Frontend10 tests/lint/format/type/build passed. Two additional optional cases
brought the actual PostgreSQL17.11 suite to10 passes, with runtime schema CREATE revoked:
metadata compatibility, inventory restart/private projection, concurrent caps and idle
expiry. Disposable database/role/container credentials were removed. Dependencies did not
change from the clean step4 audits. [Independent review](inventory-review.md) is scoped;
whole-roadmap consolidated verification remains pending.

Federation validation (2026-10-21, author run through the lean-ctx CLI): the `inventory`
slice passed 348 tests (72 new) with Ruff and 13-file formatting clear; frontend 235 tests,
lint, format check, TypeScript and build passed. After review round 1 (author proof): 350
passed (74 new, adding distinct configured-site isolation) with the same gates clear. The only existing-test change is the
bounds test's request cap and count, 13 to 14, for the one added request.

Independent proof (Codex) on the frozen round 1 source, tests and runner:
- **Backend:** the `inventory` slice passed 350 in 36.63 s, Ruff clear, 13 files formatted.
- **Frontend:** 235 tests, lint, Prettier, TypeScript and build passed.
- **Review:** Codex reviewed and accepted the round 1 diff.

Native 11.4 acceptance, mounted proof and full consolidated verification remain pending; see
[federation validation](federation-validation.md).

Actual browser fixtures use real clients/registry/service/traces/snapshots/worker with only
upstream HTTP replaced. They show stopped runtime, denied/unconfigured catalogs, expired
validity, unknown OS/connectivity, missing gateways, durable inventory collection, restart,
reader isolation and session recovery. No real credential or live Portal mutation occurred.

Real setup requires exact registered bases, network/CA trust, permitted live admin reads,
and separate backend collector credentials/expiry. Confirm deployment certificate paths
and privileges. These are pending setup/live checks, not full-product completion. Exact
primary resource/version sources are linked in the acceptance contract.
