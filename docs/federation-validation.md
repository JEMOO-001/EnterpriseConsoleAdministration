# Federation validation: Portal-reported results for configured registrations

This bounded slice adds Portal's own federation validation result to Enterprise inventory,
for registrations that match backend configuration. It does not complete platform
monitoring, alerts, thresholds or administration. The
[full specification](Data%20About%20Idea/enterprise-console-full-spec.md), the
[inventory acceptance contract](inventory-acceptance.md) and
[inventory implementation evidence](inventory-increment.md) remain authoritative.

## Operator workflow

Sign in, open **Servers & services** under Enterprise inventory and select **Inspect
environment**. The same single inspection updates every inventory section and saves one
private snapshot. Each validated registration appears as its own **federation validation**
row beside the server rows, with its own observation and a separate coverage catalog. A
route visit reads the latest saved snapshot without contacting Portal.

A saved inspection without the validation catalog shows a fixed notice: missing coverage is
not an empty or passing result. The notice does not claim the report is old; it invites a
fresh inspection with the current account. Present but empty or incomplete validation
catalogs show their own evidence instead. Page keys, private cache purge and the explicit
inspection action are unchanged. This rests on source review, types, lint and the build;
mounted navigation, keyboard and layout behaviour remain pending.

## Fixed source

| Resource | Native GET (configured Portal, `f=json` only) | Introduced | Privilege |
|---|---|---|---|
| Validate a federated server | `portaladmin/federation/servers/{serverID}/validate` | 10.4 (`adminUrl` in the response since 11.1) | Servers |

Source: [Esri: Validate Server](https://developers.arcgis.com/rest/enterprise-administration/portal/validate-server/).
These are documentation facts, not verified responses or privileges from the real 11.4
target. The aggregate
[Validate Servers](https://developers.arcgis.com/rest/enterprise-administration/portal/validate-servers/)
resource is deliberately not used: Portal would validate every registration, including
ones the Console is not configured for, with fanout no Console row bound limits, inside one
12-second request deadline. There is no fallback to it. Data Store `validateAllDataItems`
is a POST and stays outside this read-only slice, as do federate, unfederate, update,
restart and every configuration change.

The read uses the existing `CollectionRun`/`InventoryClient` path: the configured Portal
only, the session's (or backend collector's) live Portal credential, current/final session
checks, the shared outbound gate, verified TLS, no redirects or retries, a 12-second
request deadline and a 2 MiB body bound. The registration ID is used only as one encoded
path segment; the trace records only the template. A 498/499 token rejection ends the
session and withholds the report and snapshot. A validate request may cause Portal-side
work against that Server; the Console reports what Portal said, not what happened there.

## Which registrations are validated

Portal's registration list (`portals/{portalId}/servers`) is examined as before: at most 10
selected rows. A selected row is validated only when all of these hold:

- its public URL and reported admin address match a configured Server target (below);
- it is the first occurrence of its ID in the selection; and
- its ID occurs exactly once across the first 256 returned registrations. Every scanned
  ID counts, even on a row whose address or other fields are malformed, so a later
  same-ID row still makes the ID ambiguous.

If Portal returns more than 256 registrations, no validation is requested at all, the
inspection is marked limited and the catalog says why: an unseen duplicate could contradict
any selected row. Existing first-10 configured enrichment keeps its prior behaviour.
Unconfigured, ambiguous, invalid and unselected registrations never cause a validation
request. Nothing about omitted rows appears in public notes beyond integer counts of the
selected rows.

### Configured address relationship

Configuration keeps the Administrator API root (for example
`https://admin.example:6443/arcgis/admin`), because Server reads append to it. Esri documents
a registration's `adminUrl` as the site base (`.../arcgis`), and the API root as that
context followed by `/admin`
([Servers](https://developers.arcgis.com/rest/users-groups-and-items/servers/),
[Administrator Directory](https://enterprise.arcgis.com/en/server/11.4/administer/windows/about-the-arcgis-server-administrator-directory.htm),
[Server Administration](https://developers.arcgis.com/rest/enterprise-administration/server/overview/)).
A reported admin address therefore matches when it equals either:

- the configured API root (the earlier exact rule, unchanged); or
- the configured API root with its single terminal, lowercase `/admin` segment removed,
  only when at least one context segment remains.

Host, port and context must still be identical after the existing canonical parsing.
There is no prefix, alias, redirect, HTTP, query or credential acceptance. Roots without
that terminal segment, or with no remaining context, match exactly only; no mapping is
invented. Every Server request still uses the configured public URL and the configured API
root; a discovered address is compared, never contacted or extended. A server row records
which relationship matched as `Admin address match`. `TrustedTarget` semantics did not
change. Snapshots saved before this change are not rewritten; a documented-shape server
recorded then as not configured stays as observed.

## Response admission

A status is admitted only when, in order:

1. `serverId` is text exactly equal to the requested ID (case-sensitive, untrimmed);
2. `adminUrl` matches the same configured relationship, parsed for comparison and then
   discarded; and
3. `status` is exactly `success`, `success with warnings`, `failure` or `undetermined`.

A failed check withholds the status with a fixed reason and failure code:
`VALIDATION_IDENTITY`, `VALIDATION_ADDRESS` or `VALIDATION_STATUS`. Native `messages`,
`adminUrl` and every other field are dropped and never returned, stored or logged. A Portal
older than 11.1 returns no `adminUrl`, so its statuses would all be withheld. A registration
replaced between listing and validation with the same ID and site is not detectable. If
the target's actual status spellings differ from the documentation, rows stay withheld until
native acceptance.

`undetermined` and `failure` are reported statuses, not verdicts. Health is always unknown.
The result is Portal-side validation as Portal reported it: not Console-host readiness,
Server health, service availability, current or atomic identity, nor a root cause. The
Server row keeps its independent readiness observation, and the separate validation row
means a healthy readiness badge cannot hide a reported failure.

## Read states

Each eligible row is registered before any read and records one of:

| Validation read | Meaning |
|---|---|
| Not started within this collection | No read was admitted, typically because an outer bound ended the inspection |
| Not started: the inspection request bound was reached | The 120-check bound was reached before admission; no request existed |
| Not started: the 30-second validation bound was reached | The pass deadline expired before this row's turn |
| Console read attempted; no completed response | Admitted, but the inspection ended before a response; dispatch and Portal's own check are not established |
| Console read attempted; the Console stopped waiting at the 30-second validation bound | As above, ended by the pass deadline; if Portal began its check it may still be working |
| Console read ended without usable validation evidence | Refusal, redirect, malformed or non-object body, ArcGIS error or the 12-second request deadline |
| Console read returned a response | Then identity, address and status admission decide what is shown |

Admission happens before the client gate and HTTP dispatch, so an attempted read is never
described as sent. Stopping waiting does not cancel, kill or prove anything about Portal-side
work.

## Coverage catalog

One `federation_validation` catalog for `Portal` is registered as uninspected before the
inspection deadline starts. Its count is the number of retained rows with an admitted
reported status, including failure and undetermined; it is never a count of successes. Its
fixed message gives integer counts of eligible registrations, eligible rows retained in the
report, eligible rows not retained, retained statuses, selected unconfigured registrations
(deliberately outside validation scope) and selected ambiguous IDs.

The not-started and read-without-admitted-status counts describe **retained rows only**. All
eligible rows are registered before any read; if the resource bound stops that registration,
the remaining eligible rows are absent from the report and are counted only as "not retained
and not inspected", never as any read state or outcome. The not-started count is the exact
membership of the three known not-started states.

Coverage is complete only when the listing was obtained and fully selected (at most 10
rows, none invalid or duplicate), the scan finished, at least one registration was
eligible, and every eligible status was retained without interruption. It is never complete
by vacuous truth. These cases stay distinct:

- **No Server targets configured** on the backend (`not_configured`).
- **No selected match**: targets exist but no selected registration matched with an
  unambiguous ID. This does not establish that no configured Server is federated.
- **Listing unavailable**: the organization or registration list could not be read.
- **More than 256 registrations**: validation withheld as above.

The pre-existing `servers` catalog is unaffected and is still marked complete only after the
original Server enrichment finishes.

## Collection priority and bounds

The inspection now runs in three passes: every selected registration row, then validation,
then the unchanged Server healthcheck, token exchange, services, machines and data stores.
Server rows therefore appear before any Server request, which is an explicit ordering
change. Validation goes ahead of wide Server traversal so that traversal cannot always
starve it. The tradeoff is deliberate: at most 10 extra checks and 10 extra resources from
the existing 120 and 300.

A nested 30-second deadline limits validation's own pass, which leaves later Server
enrichment only a chance at the remaining budget: earlier work or the outer deadline can
still exhaust it. Only its own
expiry is handled (`Timeout.expired()`); the outer 90-second deadline, task cancellation and
sign-out propagate unchanged. After the pass deadline, enrichment continues if the overall
budget allows; that is a chance, not a guarantee, and cooperative cleanup can outlast a
cancellation. The coverage count and completeness are recomputed without awaiting from the
rows actually retained, including after request or resource exhaustion. The 90-second,
120-check, 300-resource, 12-second, 2 MiB and 110-second collector bounds are unchanged.
Nothing is retried.

## Storage and compatibility

Rows are saved inside the existing private inventory snapshot: exact actor and Portal, 20
per actor, 1000 per Portal, 30 days, 512 KiB per report. No migration occurred. Saved reports
from earlier versions still open. A Console version older than this slice can be unable to
read a snapshot containing the new category; no data deletion or downgrade was authorized or
performed, and only the existing caps and 30-day pruning remove rows. A stored result
describes its original observation and identity, not current authority. The backend
collector uses its own configured identity and confirms it before and after saving.

## Verification and pending acceptance

New synthetic backend cases (33 in `test_inventory_targets.py`, 41 in
`test_inventory_federation_validation.py`) cover selected scoped regressions:

- the documented and legacy address shapes, with unchanged actual configured healthcheck and
  `/arcgis/admin/` request paths; wrong scheme, origin, port, context, case, extra segment,
  encoding, credential, query, fragment and non-text values; roots without a derivable site;
  public mismatch and gateways. No existing trust assertion changed;
- one fixed GET per eligible registration (method, host, `f=json`, session header, order after
  the listing and before any Server request), no aggregate call, no retry;
- ID and address association, the closed status allowlist and safe withheld states;
- scoped refusals (HTTP 403, ArcGIS 403, 404, redirect, malformed and non-object bodies,
  request timeout), HTTP 498 and ArcGIS 499 session rejection, and held sign-out with bounded
  release/settlement in `finally`;
- the 256-row scan boundary, more than 256 rows, a duplicate beyond the selection with a
  malformed address, no targets versus no selected match versus an unavailable listing;
- pass deadline, request deadline, request bound, outer deadline and resource bound with their
  distinct read states, continued enrichment after the pass deadline only. Retained-row
  state counts are separate from eligible rows the resource bound omitted;
- two distinct configured sites (separate keys, public bases, admin roots, registrations,
  native responses and exchanged Server tokens), in two cases:
  - one site's scoped refusal and the other's properly associated reported `failure` stay
    independent, with unknown validation health and each site's own healthy readiness;
  - a response naming site B's registration but carrying site A's valid administrative
    site withholds B's status as `VALIDATION_ADDRESS` instead of matching any configured
    site, while A's own status is kept and B's enrichment still runs;
  - in both, each row keeps its own configured target and registration ID; exactly two
    fixed Portal GETs are sent; healthchecks and admin reads stay under each site's
    configured public URL and admin root; each admin root receives only the token exchanged
    for its own public base; the Portal credential goes only to Portal; and private
    sentinels and every token stay out of the response and storage;
- private sentinels absent from responses, persisted storage, captured logs and traces;
- the backend collector with its separate credential.

The existing `test_inventory_bounds.py` request cap and count moved from 13 to 14 for the one
new request, keeping the same interruption point; no other existing assertion changed.

Author proof (Claude, through the lean-ctx CLI): the `inventory` backend slice passed 348
tests in 36.29 s with Ruff and 13-file formatting clear; frontend 235 tests, lint, format
check, TypeScript and build passed. After review round 1 (distinct-site proof, retained-row
labels, comments and wording): 350 passed in 36.31 s, Ruff and 13-file formatting clear, no
warnings reported; the frontend gates passed again.

Independent proof (Codex), on the frozen round 1 source, tests and runner:
- **Backend:** `python scripts/backend.py check --slice inventory` through the lean-ctx CLI
  reached terminal exit 0. Ruff clear, 13 files formatted, 350 passed in 36.63 s, no warnings
  reported.
- **Frontend:** `npm test` 235 passed, with none failed, skipped or cancelled, in 636.5507 ms.
  `npm run lint` reported no warnings or errors, the Prettier check was clear, and TypeScript
  plus the build passed (main 492.49 kB, `UsageHistoryPage` 96.04 kB).
- **Whitespace:** the unstaged Git whitespace check was clear.
- **Review:** Codex reviewed and accepted the round 1 production, test and documentation diff,
  including the exact distinct-site proof and the retained-versus-eligible count and scope
  corrections.

This is bounded synthetic proof only. No native, mounted or full-product check was run.

The limitations above still apply:
- **Health:** validation health stays unknown.
- **Coverage:** completeness concerns configured-registration coverage, not success.
- **Identity:** a stored result describes its original observation and identity, not
  current or atomic identity.
- **Cancellation:** stopping waiting does not stop Portal-side work.
- **Downgrade:** older Console versions may be unable to read new snapshots.

Pending:
- **On the target Portal:** real 11.4 responses, the Servers privilege, actual status
  spellings and `adminUrl` shape, and Portal-side timing and effects.
- **UI:** mounted browser, navigation, keyboard and responsive proof.
- **Consolidated:** full consolidated backend and product verification.

Federation health, thresholds, alerts and administration remain unimplemented. This slice
does not complete monitoring, the Console or the security checklist.
