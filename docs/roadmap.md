# Ordered implementation roadmap

Completed checkpoints: foundation health/navigation (`e3385d5`), then read-only
content, dependencies, and sharing prerequisites (`3f0041d`), and Portal sign-in
with isolated sessions (`4f9c4d8`), read-only directory (`47b3f99`), and
membership-aware sharing investigation (`35d35f0`), and durable operation records
with public health collector jobs/schedules (current checkpoint). These are partial
capabilities of the full specification, not a finished administration product.

| Order | Increment | Observable result | Status |
|---|---|---|---|
| 1 | Portal sign-in and sessions | Verify the operator identity; scope reads to that browser session; enforce expiry and sign-out. | Implemented; live valid-credential check pending |
| 2 | Users, groups, and roles | Search visible users; inspect account details, reported privileges/memberships, groups and member pages, and permitted custom-role catalog. | Implemented; live authenticated reads pending |
| 3 | Membership-aware access investigation | Compare item sharing with the selected user's observed memberships; retain unknown service/session access. | Implemented; live private evidence pending |
| 4 | Operation records and background jobs | Persist private traces/history and run public health collectors with durable progress, cancellation, retries, and schedules. | Implemented locally; production PostgreSQL and authenticated collectors require later setup/work |
| 5 | Enterprise inventory and health | Discover and inspect federated servers, services, data stores, machines, gateways, and certificates. | Planned |
| 6 | Monitoring and Logs Center | Collect service statistics, Windows/database metrics, and Portal/Server/Console logs. | Planned |
| 7 | Performance diagnosis | Show latency breakdowns, baselines, evidence-ranked causes, and correlated investigation timelines. | Planned |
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
Next implementation goal: **5 — Enterprise inventory and health**, with trusted
targets, observed federation/services/machines/data stores, and independent health.
See [the inventory acceptance contract](inventory-acceptance.md).
