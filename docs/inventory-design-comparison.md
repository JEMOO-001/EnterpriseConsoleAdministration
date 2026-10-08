# Inventory design comparison

Comparison date: 2026-10-08. Scope: roadmap step 5 inventory sections and the
Enterprise inventory addition to collector runs and schedules.

The finished UI extends the incumbent **Evidence Workspace** in Operate mode.
It keeps the white work surfaces, pale canvas, slate navigation, blue actions,
compact Segoe UI typography, thin rules, labeled status colors, and contained
evidence tables. The new resource and catalog content fits that established
grammar without changing the visual identity or imposing a universal page layout.

## Authority and scope

[DESIGN.md](../DESIGN.md) remains the normative token source; its
[existing sidecar](../.impeccable/design.json) remains the historical specimen
and metadata snapshot. Both were preserved. Their scoped Git diff was empty
during this comparison.

The comparison uses incumbent source, shared components, the finished inventory
source, and nine saved synthetic captures. There is no approved replacement
visual identity or raster comparison comp. The acceptance boundary is
[inventory-acceptance.md](inventory-acceptance.md); whole ArcGIS Enterprise 11.4
administration remains the product scope. These screens expose bounded observed
inventory, private snapshots, and a separately configured backend collector.

## Comparison with the incumbent

| Area | Incumbent grammar retained | Inventory expression |
| --- | --- | --- |
| Shell and navigation | Existing slate task map, environment/account bar, page-heading hierarchy, and directory section links | Five routes present Servers & services, Machines, Data stores, Gateways, and Certificates under Enterprise inventory. |
| Inspection action | Blue primary action, adjacent scope guidance, request states, and compact read metadata | Inspect environment explicitly updates every section, identifies the current account and private snapshot, and states the 90-second allowance. Route visits read the saved snapshot. |
| Resource comparison | White ruled table, pale header, muted supporting labels, readable status badges | Resource, Target, Observed health, and Evidence columns keep resource identity beside the observation. A persistent search label filters the observed resources locally. |
| Facts and checks | Native evidence disclosure, ruled label/value facts, compact metadata, and breakable code references | Each resource opens safe facts and individual observations with source, time, duration, availability, HTTP status, and ArcGIS code when present. |
| Catalog visibility | Ruled evidence lists, native disclosure, explicit Unknown, and readable explanatory copy | Catalog rows show target, category, observed count, and completeness within inspected scope. Their checks remain separate from resource health. |
| Scope and missing evidence | Existing pale blue limitations panel, bordered empty surface, red request alert, and session recovery | No saved snapshot, no observed resources, unavailable requests, inspection limits, missing configuration, and ended sessions retain distinct explanations. |
| Backend collection | Existing operations run list, status labels, actions, and labeled schedule controls | A separate inventory action reports backend credential availability. Inventory runs show counts and a snapshot link; schedules add a collector selector and explain that browser tokens are not saved. |

`inventory.css` uses the existing muted and rule variables and inherited shared
table, filter, control, and limitations styles. It adds no palette primitive,
font family, shadow vocabulary, or raster asset. Health continues to pair a dot
and readable Healthy, Degraded, Unavailable, or Unknown label with its existing
semantic colors.

The captures illustrate the intended distinctions: configured STARTED beside
runtime STOPPED; healthy ArcGIS machine runtime beside unknown OS health;
observed data registration beside unknown connectivity; expired certificate
validity without a claim about deployed TLS trust; and missing gateway
configuration beside Unknown. The service catalog's HTTP 200 / ArcGIS 403
evidence remains visible as an unavailable inspection. Collector completion
describes the run, while resource observations and catalog completeness describe
its evidence.

## Layout and interaction

The inventory table has a local 740px minimum width inside the shared horizontal
scroll region. The corrected 390px data-store capture shows the region scrolled
to expanded evidence; the facts remain within the table while catalog summaries
and scope text wrap below it. At 643px, the gateway page uses the existing drawer
shell and wraps the unconfigured catalog evidence. The supplied capture checks
reported document widths of 375px at the 390px viewport and 628px at 643px,
without document overflow. These measurements were supplied, not rerun here.

Inventory inherits the existing responsive heading, filter, empty-panel,
limitations, and navigation behavior. Facts use a two-column label/value grid
within their evidence cell and allow long values and sources to wrap. Its local
table width and column proportions remain surface measurements, not new global
tokens. The collector addition inherits operations control stacking and schedule
layout behavior.

Source inspection confirms persistent input labels, native `details`/`summary`
disclosures, a named focusable table-scroll region, real table headings, named
section navigation, and the shared visible focus treatment. Busy inspection
disables its action. Loading uses a status region, request failures use an alert,
and retained reports are identified as the last successful read. Inventory
queries are scoped to the verified session context and require authentication;
the shared session boundary replaces inventory with explicit recovery when the
session ends. The separate reader capture shows that account's empty snapshot
state, without the owner's resource evidence.

## Evidence and verification limits

Source inspection covered `DESIGN.md`, `.impeccable/design.json`, `PRODUCT.md`,
`docs/implementation-status.md`, the prior operations comparison, inventory
acceptance, `frontend/src/features/inventory`, its API contract and stylesheet,
route composition, operations queries/request states, collector runs/schedules,
the session boundary, and applicable shared styles.

All nine files below were opened. They are local synthetic fixture evidence,
not live Portal observations or shipped raster assets. Their directory is
`C:/Users/RTX/.codex/visualizations/2026/10/07/01a1163d-1034-7610-b0fb-b929ec5e8239/`.

| Saved capture | Evidence |
| --- | --- |
| `inventory-services-desktop.png` | Desktop shell, stopped service runtime, reported untrusted site, partial/denied catalog, and scope |
| `inventory-certificates-desktop.png` | Certificate facts and expired validity with explicit TLS limitation |
| `inventory-machines-desktop.png` | ArcGIS runtime observations and separate unknown OS health |
| `inventory-datastores-mobile-corrected.png` | 390px contained table, expanded registration/connectivity facts, wrapped catalogs and scope |
| `inventory-gateways-user-643-corrected.png` | 643px empty resources and expanded missing-configuration evidence |
| `inventory-collector-desktop.png` | Separate backend inventory collector, completed run, snapshot link, and schedule selector |
| `inventory-expired-desktop.png` | Session-ended recovery replacing inventory |
| `inventory-empty-desktop.png` | Signed-in account with no saved inventory |
| `inventory-reader-isolation-desktop.png` | Separate reader account with no saved inventory |

The implementation handoff reports a fresh finish-review disposition of **Ship** for the local UI,
with no material UI fixes. Two cropped evidence files were corrected through
capture bounds without UI changes. This comparison does not extend that verdict
to live Enterprise behavior or production deployment. It inspected source and
static images only; it did not independently rerun tests, builds, keyboard or
browser workflows, or live computed-style checks. No detector pass is claimed
for the permanently blocked Impeccable detector. No generated raster assets
require provenance.

## Historical coverage and nonblocking notes

The preserved sidecar is dated `2026-10-07T17:29:21Z`; its extraction provenance
and specimens cover foundation, content/investigation, and authentication,
without cataloguing the later inventory or collector extension. `DESIGN.md`
also retains its earlier extraction provenance. The saved captures retain the
existing footer label `Read-only workspace 0.4`. These are reported historical
coverage/version markers, not reasons to regenerate the incumbent visual system.

Two nonblocking copy notes remain from the finish review: a search with no
matches reuses “No resources observed in this section,” and the empty collector
message mentions only the public health collector. They were recorded without
reopening the completed UI polish pass. No required material design issue was
identified by this comparison.
