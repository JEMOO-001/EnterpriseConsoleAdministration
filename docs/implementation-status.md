# Implementation status

What is implemented, what is tested, and what is not yet verified. This page is a
summary of the code as it stands; each capability has a page under `docs/` with its
contract and limits.

Legend: **Done** means implemented and covered by automated tests. **Gated** means
implemented but disabled by default and reachable only through explicit configuration,
an exact grant and a preview. **Partial** means the read side works and part of the
scope is missing. **Not started** means planned only.

## Reads

| Capability | State | Notes |
|---|---|---|
| Portal health and reachability | Done | Fixed timeout, verified TLS, no redirects. Timeouts, TLS failures and ArcGIS error bodies are reported as Unknown, never as an outage. |
| Content search and item detail | Done | Query, owner, type and sharing filters, paged results. Item data document is read, not interpreted. |
| Dependency inspection | Done | Bounded by depth, node count, link count, time and response size. External and foreign URLs are recorded as unverified evidence and never fetched. |
| Access investigation | Done | Compares the subject's reported organization and group memberships with the item's visible sharing. Missing or conflicting facts stay Unknown. |
| People, groups and roles | Done | Visible users, groups and the permitted custom-role catalog, plus exact username lookup for accounts missing from the search index. |
| Enterprise inventory | Done | Federated servers, services, machines, data stores, gateways and certificates, saved as private snapshots. |
| Logs and diagnostics | Done | Bounded Portal and Server log events, the console's own operation history, granted IIS agent snapshots. Log settings are read, not changed. |
| Usage history and monitoring | Done | Five-minute and hourly UTC buckets, raw slices retained 14 days, materialized buckets up to 365 days. Gaps stay marked incomplete. |
| Database and host metrics | Done | Separately granted native aggregate readers and Windows/IIS agent endpoints over HTTPS. |
| Alerts | Done | Fixed local policy over saved health observations. Sends no external notification. |
| Performance diagnosis | Done | Every read is recorded as an operation with its spans and steps, and can be compared with earlier comparable operations. |
| Jobs and schedules | Done | Health, inventory, log/report and metric checks can run as jobs, be retried as a new run, and be scheduled under a separate backend identity. |

## Writes

All writes are off by default. Each one needs explicit configuration, an exact grant
for the target, and a preview before it runs.

| Action | State | Notes |
|---|---|---|
| Item sharing and unsharing | Gated | Shares an item together with the dependencies it needs, and unshares only items nothing else uses. |
| Member administration | Gated | Creating users, roles and groups, and changing membership, behind a local switch. |
| Data store validation | Gated | Runs validation against a configured data store. |
| Temporary log level | Gated | Sets a temporary FINE level and restores it under a separate recovery identity. |

## Not yet verified

- No acceptance run has been recorded against a live ArcGIS Enterprise 11.4 site for
  any capability. All automated tests use mock transports or the synthetic fixtures
  described under `docs/`.
- SQL Server native monitoring is implemented behind the supervised native transport;
  driver, TLS, permissions and the native connection still need environment acceptance.
  Synthetic tests do not establish that these checks have passed.
- Browser compatibility, responsive behaviour and keyboard navigation have only been
  exercised in the development build.
