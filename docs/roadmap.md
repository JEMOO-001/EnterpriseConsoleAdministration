# Ordered implementation roadmap

Completed checkpoints: foundation health/navigation (`e3385d5`), then read-only
content, dependencies, and sharing prerequisites (`3f0041d`), and Portal sign-in
with isolated sessions (`4f9c4d8`), read-only directory (`47b3f99`), and
membership-aware sharing investigation (`35d35f0`), and durable operation records
with public health collector jobs/schedules (`0474e90`), and Enterprise inventory
with private snapshots and authenticated collectors, followed by protected
monitoring reads (`09e7b95`), fixed log/report collectors (`890d701`), and the
optional isolated Oracle transport (`9768beb`). Private native usage history and
database/host metric collectors are saved at `fee8379`; Oracle setup checks and
dependency metadata at `43020bc`. Private Console traces and granted IIS snapshots
are integrated into Logs Center at `fc0ecc0`. The next verified increment adds
bounded private Console operation performance diagnosis. These are
partial capabilities of the full specification, not a finished administration product.

| Order | Increment | Observable result | Status |
|---|---|---|---|
| 1 | Portal sign-in and sessions | Verify the operator identity; scope reads to that browser session; enforce expiry and sign-out. | Implemented; live valid-credential check pending |
| 2 | Users, groups, and roles | Automatically browse/filter visible user and group cards, sort across pages, inspect account details, reported privileges/memberships, groups and member pages, and permitted custom-role catalog. | Implemented locally; recent mounted and live authenticated reads pending |
| 3 | Membership-aware access investigation | Select a user and item by name; compare sharing with observed memberships and follow visible dependencies; retain unknown effective service/session access. | Implemented locally; recent mounted and live private evidence pending |
| 4 | Operation records and background jobs | Persist private traces/history and run public health collectors with durable progress, cancellation, retries, and schedules. | Implemented locally; production deployment pending |
| 5 | Enterprise inventory and health | Discover and inspect federated servers, services, data stores, machines, gateways, and certificates. | Implemented within documented bounds; trusted targets, privileges and separate collector credentials require real-environment setup |
| 6 | Monitoring and Logs Center | Collect service statistics, Windows/database metrics, and Portal/Server/Console logs. | In progress: protected native reads/UI, retained collections, remote session-bound tail, PostgreSQL and Windows/IIS readers, fixed log/report and database/host jobs/schedules, private service history, optional isolated Oracle/SQL Server transports, bounded Console/IIS reads plus unattended snapshot plans and manual source-specific native log-code filters and current Portal/Server logging-settings reads plus internal exact-grant/preservation/private-baseline foundations implemented locally; further source/correlation and governed write workflows remain unfinished; optional drivers/native compatibility require environment setup |
| 7 | Performance diagnosis | Show latency breakdowns, baselines, evidence-ranked causes, and correlated investigation timelines. | In progress: private Console diagnosis, earlier operation comparisons, fixed Portal/Server information and configured service empty-count reads with retained native phases/manual UI, retained hourly average-response comparison and transient fresh Server logs-for-hour context implemented locally; recent visual proof, further service probes, lifecycle-aware baselines, evidenced service/host/database correlation and investigation timelines remain unfinished |
| 8 | Content validation and best practices | Expand references, reverse dependencies, broken-item validation, sharing matrices, and actionable checks. | Planned |
| 9 | Alerts and incidents | Add rules, deduplication, maintenance windows, notifications, and reports. | Planned |
| 10 | Administration actions | Apply supported item/user/group/service changes through preview, authorization, audit, snapshots, bulk progress, and supported recovery. | Planned |
| 11 | Organization settings and security | Manage supported organization settings, licenses, policies, certificates, identity providers, and webhooks. | Planned |
| 12 | API Explorer and Windows operations | Provide controlled API execution, an allowlisted operations agent, backups, restarts, and configuration drift checks. | Planned |
| 13 | Deployment readiness | Complete HTTPS, Console permissions, persistent-session/storage choices, backup procedures, and shared-use deployment checks. | Planned |

Monitoring and diagnosis precede administration, following the product
specification. Request traces and audit storage must exist before Portal writes.
User/group work precedes membership-aware findings. Federation and service
discovery precede service-aware investigations. Some read-only health and content
work already exists and will be expanded in its corresponding increment.

Each increment ends with meaningful verification, honest implementation status,
updated guidance/design where applicable, and a local Git checkpoint. Unknown
health, visibility limits, synthetic test data, and inferred findings stay explicit.
No individual increment is full production approval.

Full scope: [product specification](Data%20About%20Idea/portal-console-full-spec.md).
Current evidence: [implementation status](implementation-status.md).
Next implementation goal: **6 — Monitoring and Logs Center**, using the configured
inventory boundary for actual supported statistics/log reads and explicit metric sources.
Step 5 scope and evidence: [inventory implementation](inventory-increment.md) and
[inventory acceptance contract](inventory-acceptance.md).
Step 6 current bounds/proof: [monitoring implementation](monitoring-increment.md).
Current verified history/collector extension: [native service history](usage-history.md)
and [native metric collectors](metric-collectors.md). Oracle driver installation,
deployment certificate validation and real native connections remain configuration
and verification requirements, distinct from the implemented transport.
Console/IIS source bounds and local proof: [native Logs Center](log-center-native.md).
Unattended snapshot bounds and setup: [native log collectors](native-log-collectors.md).

Current logging-settings bounds/proof: [native settings read](log-settings-read.md).
Next monitoring implementation: [governed temporary detailed logging](temporary-detailed-logging.md).
