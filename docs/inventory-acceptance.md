# Enterprise inventory and health: acceptance contract

Roadmap step 5 follows durable operation records and workers. The local implementation
now wires trusted targets, actual bounded inventory reads, private snapshots, six UI
sections and separately authenticated collectors. This contract defines its acceptance
boundaries; [implementation evidence](inventory-increment.md) records what is verified
and what requires real-environment setup. The full specification remains authoritative,
including infrastructure, gateway, platform, service and content health. Metrics,
performance, administration and Windows operations have their later increments.

Historical trust primitive verification (2026-10-08): 52 adversarial/canonicalization
cases passed within the full backend gate (439 passed, eight opt-in PostgreSQL skips,
Ruff lint and 87-file formatting clean). No frontend or network behavior changed.

## Sources and identity

Discover the signed-in organization's federated server records from Sharing API
`portals/{portalId}/servers`. Preserve reported server IDs, roles, functions, and
public/admin addresses through explicit DTOs. Discovery is a list of reported
resources, not proof of availability or authorization to contact each address.
This resource is Enterprise-specific. [Esri: Servers](https://developers.arcgis.com/rest/users-groups-and-items/servers/)

Inspect Portal machines through `portaladmin/machines`. Report machine name,
primary/standby role, platform, and observation time. Access failures remain
explicit; a denied machine catalog does not mean no machines exist.
[Esri: Portal Machines](https://developers.arcgis.com/rest/enterprise-administration/portal/machines/)

Use the current session's validated identity for interactive reads. Server-token
exchange uses Portal `generateToken` with the Portal token and a registered
server's public URL; never ask the browser to retain server credentials. Exchange
and subsequent reads must share the session lease and withhold late results after
sign-out or expiry. Standalone servers require a separately configured credential
boundary; do not reuse a Portal token indiscriminately.
[Esri: Generate Token](https://developers.arcgis.com/rest/users-groups-and-items/generate-token/)

## Outbound trust and data minimization

Configure trusted targets on the backend. An API parameter, discovered admin URL,
machine URL, layer URL, or redirect cannot extend that trust. Bind every request
to a configured HTTPS origin, port, and base path; reject user info, fragments,
query credentials, path traversal, protocol changes, and encoded path escapes.
Use fixed endpoint constructors, TLS verification, no redirects, bounded response
sizes, the shared outbound concurrency gate, and total request deadlines.
A reported Server admin address is compared with the configured admin API root, or with
the documented registration site base derived from it by removing one terminal `/admin`
when a context segment remains; requests always use the configured bases.
Configured internal Enterprise hosts require explicit configuration, not general
permission to scan the internal network. DNS/TCP/TLS observations target only
these configured hosts and ports.

Allowlist persisted and returned fields. Registered data-store responses can
contain encrypted passwords and connection strings; omit the entire credential
material, not just clear-text passwords. Do not expose arbitrary service JSON,
machine paths, certificates with private keys, configuration stores, upstream
error messages, or authorization headers through inventory or history.
Inventory remains private to the verified actor and configured Portal, including
stored snapshots and collector results.

## Observable inventory

- Servers: reported federation/hosting facts, configured target match, independent
  public health observation, and administrative-read availability.
- Services: folders and supported service types, service identity and observed
  configured/current status, safe pooling/timeout facts, and explicit catalog
  completeness. Traverse actual folders within count, request, and time limits.
  Never infer a healthy service from its name or a successful catalog request.
  [Esri: Server Services](https://developers.arcgis.com/rest/enterprise-administration/server/services/)
  distinguishes the service catalog from the individual status resource. Keep
  `configuredState` and `realTimeState` separate; configured `STARTED` is not
  proof that a service is currently started.
  [Esri: Service Status](https://developers.arcgis.com/rest/enterprise-administration/server/service-status/)
- Data stores: registered identity/type and managed/shared classification from
  bounded searches, with secrets excluded. Registration alone does not establish
  database connectivity, data-store availability, or primary/standby health.
  `findItems` requires a documented search parameter; query the supported roots
  deliberately and record omitted roots and truncation.
  [Esri: Find Items](https://developers.arcgis.com/rest/enterprise-administration/server/finddataitems/)
- Machines: reported Portal/Server members and supported status observations;
  OS health requires the later exporter/agent connection and must stay unknown
  until its measurements exist.
- Gateways: configured Web Adaptor/proxy/LB endpoints, independent reachability,
  DNS/TCP/TLS observations, and their exact scope. A public response does not
  establish IIS app-pool or proxy configuration health.
- Certificates: safe identity/issuer/validity metadata from authenticated catalogs
  and verified TLS observations, with unavailable validity distinguished from
  expired validity. Server certificate catalogs are machine-scoped; Portal
  single-machine and machine-scoped endpoints require the appropriate documented
  deployment path. No certificate import, export with private keys, or replacement
  is part of discovery.
  [Esri: Server SSL Certificates](https://developers.arcgis.com/rest/enterprise-administration/server/sslcertificates/),
  [Esri: Portal SSL Certificates](https://developers.arcgis.com/rest/enterprise-administration/portal/ssl-certificates/)

- Portal platform: documented `portaladmin/system/indexer/status` counts for `users`,
  `groups` and `search` with independent top-level `syncStatus`, and
  `portaladmin/license` member counts, version and per-entitlement expirations. Both
  are strictly projected, keep health unknown and derive no cause, reindex need,
  capacity or usability verdict. These two reads are GETs and add no POST or control;
  the inspection's separately governed federated server-token exchange is unchanged. See [Portal platform observations](portal-platform-observations.md).
  [Esri: Indexer Status](https://developers.arcgis.com/rest/enterprise-administration/portal/indexer-status/),
  [Esri: License](https://developers.arcgis.com/rest/enterprise-administration/portal/license/)

- Federation validation: Portal-reported `portaladmin/federation/servers/{serverId}/validate`
  GETs only for at most 10 selected registrations matching configuration with an ID unique
  across at most 256 scanned rows. A status is admitted only with the requested `serverId`
  and the configured administrative site in `adminUrl`, from a closed list; health stays
  unknown and readiness, health, current identity or cause are never derived. No aggregate
  validate-all call, Data Store validation POST or federation change. See
  [Federation validation](federation-validation.md).
  [Esri: Validate Server](https://developers.arcgis.com/rest/enterprise-administration/portal/validate-server/)

Every observation includes its source, time, visibility, measured response time,
and failure classification. Distinguish healthy, degraded, down, and unknown.
Keep catalog completeness separate from component health. HTTP-200 ArcGIS errors
are failures, and partial results retain completed observations. Interactive
discovery and durable collectors must use the same supported implementation and
record their actual outbound steps; schedules require backend credential
configuration for any authenticated unattended collection.

## Verification and later actions

Prove production client/service/repository composition against synthetic HTTP
fixtures and migrated temporary storage: multiple federated servers/folders,
partial and forbidden catalogs, malformed payloads, HTTP-200 errors, session
expiry during token exchange/read, untrusted discovered addresses, redirects,
encoded path escapes, limits, cancellation, credential sentinels, account
isolation, restart persistence, and actual collector execution. Inspect desktop,
mobile, and the supplied browser width with meaningful results and failure states.

Document each exact API and version requirement before implementation, checking
compatibility with Windows Enterprise 11.4. Current Esri REST pages may describe
newer features; their existence is not proof that such features ship in 11.4.
Validation operations that use POST, federation changes, service controls, data
registration, and certificate changes join the governed administration boundary
in their corresponding increments. Live checks remain pending until targets,
network trust, privileges, and credentials are configured. Missing live setup
does not excuse missing local implementations or synthetic verification.
