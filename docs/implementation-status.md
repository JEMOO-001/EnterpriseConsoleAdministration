# Implementation status

## Admitted private logging baseline — 2026-10-10

An internal complete native baseline reader now reuses current settings transport
and original-session/source/organization/registration fences. Final revalidation,
configuration/session drift, deadline and cancellation withhold private captures;
incomplete or unavailable native settings refuse them. Path-free identity snapshots
separate physical native admin base from registration identity, with one physical
key across aliases. No durable lock, write authority, mutation endpoint or automatic
restoration is supplied. Public settings responses retain their existing behavior.

Latest all-backend test run: **2619 passed,13 environment skips,one existing TestClient
warning /308.46s**; Ruff/eight-file formatting clear on changed native source and tests.
Independent local production/test review is clear. Frontend remains unchanged at66
verified tests/lint/format/types/build. Foundation checkpoint: `5f9e948`; the next
work is [durable preview/apply/restoration](temporary-detailed-logging.md).
Whole-roadmap, mounted/live and deployment acceptance remain pending.

## Temporary detailed logging foundation — 2026-10-10

Disabled-by-default exact Console grants and private native settings preservation
are implemented locally. Grants bind the configured Portal, exact operator and
Portal/configured Server source. A private baseline validates complete settings,
retains OFF/zero, projects a path-free recovery snapshot and detects preserved-field
drift. No native mutation endpoint, durable preview/apply, recovery worker or UI is
implemented by this foundation. See [remaining acceptance](temporary-detailed-logging.md).

Foundation checkpoint backend: **2580 passed,13 environment skips,one existing TestClient
warning /307.13s**, Ruff/273-file formatting clear. Independent local production/test
review is clear. Frontend remains the previously verified66 tests/lint/format/types/
build; no frontend source changed. Full-roadmap and mounted/live/deployment acceptance
remain pending. The earlier native settings checkpoint is `f89f8a5`.

## Current native logging settings — 2026-10-10

Logs Center now manually reads current Portal/configured Server logging settings
through fixed native paths and existing source/session/admission boundaries.
Reported OFF/zero values remain explicit; missing, invalid and unavailable evidence
stay unknown. Private raw settings and directories are withheld. Account/source
changes, failed refetches and current source/session failures withhold stale results.
No logging settings are changed. See [implementation and proof](log-settings-read.md).

The cancellation hang was corrected in short owned trace-storage units, preserving
ordinary transaction and native request cancellation. Actual held SQLite statements,
rollback, subsequent healthy storage and disposal regressions pass. Independent
source review is clear. Approved scoped Claude review found a stale-refetch issue;
that issue is fixed and covered with a real QueryObserver regression.

Native settings checkpoint backend verification: **2,519 passed, 13 environment skips and one
existing TestClient deprecation warning in 312.35s**, Ruff/268-file formatting clear.
Settings gate535 /76.83s, cancellation gate73 /24.21s, and synthetic fixture gate12
/5.60s passed. Current-tree frontend66 tests, lint/format/types/build passed.
Mounted/responsive/live checks, fresh deployment security/dependency acceptance and
the full remaining roadmap are still unfinished. The next monitoring slice is
[governed temporary detailed logging](temporary-detailed-logging.md); group-sharing
choose-group/preview/apply/recheck remains owed in administration.

## Named-user default and resumed roadmap — 2026-10-10

Access Investigation now defaults to the verified signed-in username. Selecting
another user keeps that subject when choosing another item; leaving the advanced
username input blank preserves the selection. An unverified or expired account
cannot trigger an implicit anonymous investigation. Public-audience checks require
**Advanced: check the public audience**. Conflicting or duplicate audience
parameters are refused locally before a request.

The report compares observed sharing and reported memberships for the selected
user. It does not impersonate that user or prove their feature-service operations.
Unknown evidence remains unknown. Group sharing still needs the supported
choose-group/preview/apply/recheck administration workflow at roadmap step 10.
No live sharing or membership change was performed.

Verification: 66 frontend tests passed, including eight audience/API cancellation
regressions; lint, formatting, TypeScript and production build passed. Independent
local source review found no actionable issues. At that checkpoint these totals
included separately unaccepted logging-settings work; its later backend acceptance
is recorded above. Mounted keyboard/responsive
and live Portal checks remain pending. The newest human continue instruction
resumes the full roadmap and scheduled follow-up; older hold notes are historical.

Latest selected enhancement, 2026-10-10: corrected the default Content browse
request and simplified browsing/access controls after the user's live screenshot
showed an empty opening page. The opening request uses a fixed inclusive creation
range instead of a bare wildcard; filters retain native clauses. Search is primary,
Filters/Sort are optional disclosures, cards emphasize names and Check access,
and access findings use short structured sharing explanations with full evidence
available below. Stable forms preserve focus across selection changes and reset
draft/error state on URL navigation. Backend content-browse: 187 tests plus
Ruff/formatting passed; frontend: 57 tests, lint/format/types/build passed.
Independent frontend source review is clear after its focus/error-reset findings.
Mounted keyboard/responsive and live Portal compatibility are still pending;
restart the development backend before checking changed Python behavior.
No Portal write capability or roadmap advancement is claimed. This browsing increment was completed during the earlier hold; the newest
human instruction above resumes the roadmap and scheduled follow-up. Logging-settings changes were unfinished
and excluded from this browsing checkpoint; their later acceptance is recorded above. See
[the corrected browsing handoff](browse-and-investigate.md).

Latest user-selected enhancement: [browse and investigate](browse-and-investigate.md).
Users, Groups and Content now open as cards with filters and bounded paging;
user/group sorting is native across pages. Privileges load on expansion, and
Access/Dependencies have named item choosers. Portal administration actions and
effective-user operation tests remain unfinished. Backend 152 tests and frontend
53 tests/lint/format/types/build passed; independent frontend source review is
clear. Mounted/responsive/live proof remains pending. The newest continue instruction above supersedes the hold; logging-settings
work was not accepted by that browsing increment; its later acceptance is recorded above.

Latest active work: roadmap step 6 now has protected Portal/Server monitoring
screens, private retained collections, session-bound polling tail, PostgreSQL
aggregates and a separately granted Windows/IIS agent integration. Fixed log/report
and database/host jobs and schedules, saved native metric snapshots and private
five-minute/hourly service usage history are implemented locally. The optional
isolated Oracle 19c transport is committed at `9768beb`; its driver is not installed
and native TLS/database compatibility remains unverified. Bounded Console/IIS
Logs Center reads now use private operation traces and separately granted native
IIS snapshots; neither source supports live tail. Fixed unattended Console/IIS
snapshot plans now reuse the existing monitoring worker and schedules, with current
local grants, private storage and lease/cancellation fences. Local-only runs do
not freshly verify the Portal account/token. See [native log collectors](native-log-collectors.md).
Optional SQL Server15–17 transport/composition is now implemented locally; native
driver installation/TLS/query compatibility remains unverified. Further source/correlation workflows and
governed detailed-logging writes are unfinished. Protected private Console trace
performance diagnosis is implemented within documented evidence bounds; further
end-to-end probes, lifecycle-aware service baselines and correlation remain unfinished. Current bounds and
verification are recorded in [monitoring-increment.md](monitoring-increment.md),
[usage history](usage-history.md), [metric collectors](metric-collectors.md) and
[native Logs Center](log-center-native.md) and [performance diagnosis](performance-increment.md). Earlier sections below
record their historical acceptance and must not be read as completion of the
full product. Whole-roadmap consolidated verification remains owed.

Current increment: [manual native log-code filters](log-code-filters.md). Backend
source-specific parsing, native forwarding, strict returned-code enforcement and
retained selector metadata are implemented locally. Final owner and independent
backend gates passed 378 tests in 60.53 and 60.79 seconds, respectively, with Ruff
and 13-file formatting clear. Final production/test/frontend review is clear.
The remote-only manual control and captured-result label passed 43 frontend tests,
lint, formatting, TypeScript and production build; independent frontend source
review is clear. Mounted and live verification remain pending.

The manual [Server logs for a usage hour](performance-log-context.md) panel now
connects fresh warning/severe logs and the private hourly comparison through an
actual request-local source admission witness and a single 90-second budget.
Same-Server/time context is explicit; service association, causality, clock
synchronization and historical continuity remain unknown. The composite is
transient, while separately committed snapshots can remain private history.
The focused owner gate passed **517 tests in58.81s** and the independent rerun
passed517 in62.75s, Ruff/eleven-fileformat clear. Independent source/test/UI review
cleared the admission-step classification correction.
Frontend **40 tests**, lint, TypeScript and production build passed. The opt-in
context preview passed40 tests17.40s and independent40 tests17.61s with Ruff and
three-file formatting clear. Broader regression passed; mounted visual and live source proof remain
unverified. No schema, dependency or source-trust expansion was introduced.

Earlier combined backend verification on 2026-10-10 (before current settings): **2,267 tests passed**, 13
environment skips and one existing Starlette/httpx TestClient deprecation warning
in 280.40 seconds, with Ruff and 254-file formatting clear. The approved background
log contains its final success sentinel. This includes the connected Server hour
context, admission-step correction and its opt-in private preview. Full-roadmap
implementation and consolidated verification remain unfinished.

Previous combined backend verification on 2026-10-09: **2,206 tests passed**, 13
environment skips and one existing Starlette/httpx TestClient deprecation warning
in259.66 seconds, with Ruff and247-fileformat clear. The approved background log
contains its final success sentinel. This includes the source-admission correction,
owned Server/service preview and unattended Console/IIS collector extension.
No optional native dependency, live source or mounted visual compatibility is
established. Full-roadmap consolidated verification remains owed.

Previous combined local verification on 2026-10-09: **2,132 backend tests passed**,
13 environment skips and one existing Starlette TestClient deprecation warning
in229.99 seconds; Ruff and241-file formatting passed. This includes both configured
Server/service probe checkpoints and the shared observation/Settings changes,
but predates the source-admission classification correction and their opt-in preview
fixture extension and unattended Console/IIS snapshot plans. Frontend **34 tests**,
lint/format, TypeScript and production build passed. This is a regression check
of current local code, not whole-roadmap completion. The latest dependency audits belong to
the earlier `09e7b95` checkpoint and reported zero known vulnerabilities. The
optional Oracle dependency overlay remains uninstalled and unaudited.

The source-admission correction passed the 667-case service-probes gate in52.77s.
Independent review and the isolated 78-case performance-admission gate passed
in20.27s, with Ruff and three-file formatting. Controlled unverified Server/service
admission now retains `SOURCE_UNVERIFIED` and safe recovery guidance; timeout,
session, storage and unrelated policy classifications are preserved. This narrow
check does not cover the preview fixture extension or complete the roadmap.

The opt-in [Server/service preview fixture](service-probe-fixture.md) is now locally
verified: builder35 tests14.01s and independent35 tests13.94s passed, with Ruff and
four-file formatting. The owned HTTPS peer exercises final-only native facts,
metadata-established connection reuse, actual owner/reader results, private reload,
cancellation cleanup and strict fixed inputs. Original inventory/usage/collector
identities are preserved and the extension defaults off. Expiry retention relies
on earlier production/API proof; mounted visual acceptance remains pending.

Unattended Console/IIS snapshots passed the final owner240-case gate in46.07s and
independent source review/corrected240-case gate in46.19s, Ruff/14-fileformat clear.
Actual native zero-Portal-contact, mixed verification, current configured/runtime
grants and credential rotation, private rereads, self-trace exclusion, real worker
cancellation/rollback/pool release, stale lease withholding and durable schedules
are covered. An existing0.2s timing-dependent deadline test was corrected to expire
a real timeout after the first commit; production deadlines remain unchanged.
Native acquisition success stays distinct from incomplete coverage. Mounted visual
acceptance and live/native compatibility remain unverified.

Console source passed 37 focused tests, IIS projection 39, and real ASGI/runtime
integration 34; independent reruns and backend/API review cleared these boundaries.
Actual synthetic browser checks covered all four source types, source-specific
filters, exact private trace links, three IIS events and two saved warning rows.
Desktop/mobile captures and fresh UI review cleared the extension. The mobile
Logs Center table contains overflow and demonstrated focused ArrowRight movement;
this does not change the separate history-table keyboard limitation below.
No live Portal/agent/database proof or whole-product completion is claimed.

Private performance diagnosis passed42 focused domain/API cases and an independent
rerun. Exact Portal/account ownership, retention before pruning, bounded causal
baseline selection, decimal-string native durations, safe projection and actual
sign-out/expiry checks are covered. Reads create no new trace, extend no idle
activity and contact no upstream peer. Actual synthetic success/failure browser
flows and four desktop/390px captures passed a fresh bounded UI review. Mobile
step overflow is contained and focused keyboard movement was observed. At320px,
no-overflow was not established; this remains a documented narrow limitation.
The full performance section is not complete.

Fixed Portal probe backend foundation passed22phase cases plus independent22,
207focused service/existing-read cases,5actualHTTPS plus independent5, and85
connected application/session/storage cases (18new). Independent review cleared
fixed paths/params, safe DTOs, real callback privacy, verified TLS/reuse and the
corrections for response-shape recording and admission timeout. Actual request
traces are durable. Native collections now have immutable typed private payloads
and retained diagnosis:103storage/API cases plus independent103/source review,
207probe regressions and reversible migration/cancellation-pool proof passed.
React controls/results passed22tests/lint/format/types/build and source review;
owned HTTPS fixture110passed. Actual manual/double-click/no-replay/account/reuse/
failure/retained-reload browser flows and four desktop/mobile captures were reviewed.
A source-reviewed correction now separates Console recording status from fixed
read failure. Post-correction visual/clean-log proof remains pending after browser
security refused the saved internal error page. See
[fixed probe foundation](performance-probes.md); no live Portal proof is claimed.

Retained hourly native average-response comparison is now implemented locally:
12 prior UTC weekday/hour slots, five complete-hour minimum, conventional median,
explicit missing/partial evidence, unknown continuity and private current-source
admission. The focused backend gate and independent rerun both passed152 cases;
actual ASGI capture/lookup cancellation, rollback/pool release and late sign-out
are covered. Root reproduced19 fixture checks; frontend26tests/lint/format/types/
build and independent source review passed. Browser visual acceptance remains
pending under the documented saved-page security block. Comparison-specific idle
expiry/storage outage and PostgreSQL execution were not newly reproduced. See
[hourly comparison](usage-comparison.md). The1460combined gate above predates this
increment; whole-roadmap consolidated verification remains owed.

Optional SQL Server transport/setup passed183focused cases; independent transport
gate152 and composition source review clear. Root verified official5.3.0 Windows
CPython3.14 wheel hash/ABI/no-runtime-dependency metadata. The shared startup owner
also corrects Oracle's creation-phase cancellation gap: root and independent
Oracle setup178passed, including three actual Windows startup regressions. These
gates are synthetic process/composition proof; optional dependencies remain
uninstalled/unaudited and no native contact occurred. The1460combined gate above
predates these changes; consolidated whole-roadmap verification remains owed.

Configured public Server information probes are implemented locally. Strict
configured aliases, current unique public/admin registration and one fixed
anonymous GET precede target-only native evidence. Server operation baselines
remain withheld because legacy history cannot establish a physical-target cohort.
Safe input refusal and logical admission-timeout trace labels were corrected in
review. The owner gate passed512 cases in36.71s; independent review and512-case
rerun in37.05s cleared the source, with Ruff and20-file formatting. Root reproduced
frontend30 tests,152-file lint, formatting, TypeScript and production build.
Real migrated ASGI tests cover private reopening, session/cancellation/storage
fences and legacy Portal compatibility; isolated HTTPS tests establish actual
TLS/refusal/reuse/bounds. Mounted/responsive UI and production environment-proxy
exclusion are not established. Service queries and whole-step completion remain
unfinished. See [configured Server read](server-information-probe.md).

Configured service empty-count probes are implemented locally. Default-empty
backend-only selections, exact registration, distinct scoped Server credentials
and current strict layer capability checks precede fixed integer-zero queries.
Only the final query contributes native/HTTP facts. The local catalog creates no
trace or idle activity, and Server/service baselines remain unavailable without
physical cohort provenance. Real migrated ASGI tests cover credential rejection,
private reload, native/body/credential absence from SQLite/WAL, actual session
expiry/sign-out, cancellation cleanup and required-storage withholding. Owned
HTTPS verifies connection reuse without borrowed phases, TLS/redirect refusal and
response bounds. The owner gate passed666 cases51.52s; independent source review
and666-case rerun51.58s cleared the increment, with Ruff/22-file formatting. Root
frontend34 tests/lint155/format/types/build passed; independent React source review
cleared. Mounted/responsive/manual visual proof and live compatibility remain
unverified. See [fixed service query](service-query-probe.md). Step7 and consolidated
whole-roadmap verification remain unfinished.

Native history's final correction passed **71 focused tests** and an independent
71-case rerun. Late/equal-time additions update protected buckets only with exact
reconstruction from surviving previous native evidence; expired/evicted siblings
cannot be fabricated. Metric collection passed **30 focused tests** and independent
review of source identity and worker lease fences. Browser checks used the actual
synthetic session/storage/worker composition: complete/partial/unknown UTC history,
six-page navigation, two saved native metric sources and a paused schedule, exact
int64 and genuine zero values. A fresh bounded UI review cleared the extension.
Horizontal keyboard movement in the new history table was not established by the
immediate ArrowRight measurement; the focusable region and contained mobile
overflow were inspected. No native/live or whole-product completion is claimed.

Scheduled log/report extension: root focused monitoring **152 passed**;
independent scheduler review **150 passed** before two additional root coverage
regressions. Frontend **16 tests**, lint/format and post-fix TypeScript/build pass.
Actual production-composition fixture queued a run, saved two private selections
and created a paused120-second schedule. Desktop/mobile inspection and a fresh
bounded UI review cleared the extension after correcting settled error wording.
Shared inventory identity regression:228 passed with Ruff/172-file format;
full whole-roadmap
verification still remains owed. See [collector limits](monitoring-collectors.md).

## Foundation increment

Acceptance: documented architecture guidance; a runnable Windows development
setup; separate FastAPI and React apps; navigation covering the agreed product;
real read-only Portal health and Sharing API probes with bounded concurrency,
timeouts, TLS verification, ArcGIS error-body handling, and explicit Unknown states;
an API-backed overview and Health page; focused backend tests and frontend checks.

The foundation increment did not implement authenticated administration, inventory,
dependency extraction, user-access testing, database persistence, workers, alerts,
or full Enterprise diagnosis. Those remain part of the product roadmap.

Verified on 2026-10-07: 31 backend tests, backend lint/formatting, frontend
lint/type checking/production build, and both dependency audits passed. Real
read-only Portal Health and Sharing API probes returned expected HTTP 200 JSON
responses from the Windows Console host. These are endpoint observations only.

Manual refresh bypasses the normal 30-second cache after a five-second minimum
interval. Concurrent retries share one probe cycle. Malformed Sharing API field
values remain Unknown. Mobile table scrolling is contained within the results
region; its hidden column label is positioned relative to that scroller.

The independent finish review resolved the manual-refresh, Sharing-response,
and mobile-overflow findings. The corrected desktop and mobile captures match
the implemented direction. This is approval of the bounded foundation only;
the remaining product capabilities stay Planned.

## Content, dependencies, and access increment

Acceptance: working Content & Apps search with query, owner, type, sharing filters,
pagination, and safe item details; bounded common item-data dependency extraction;
public sharing restriction and named-user prerequisite reports; explicit visibility,
unknown states, and recovery; organized OOP backend services and small React
components; regression tests, desktop/mobile verification, updated design and
security documentation, and a local checkpoint.

Implemented read-only endpoints: `/api/content`, `/api/content/{item_id}`,
`/api/dependencies/{item_id}`, and `/api/access/{item_id}`. All item IDs, search
parameters, and depth inputs are validated. ArcGIS HTTP-200 error bodies are
errors, malformed search responses are not presented as empty successes, and
pagination must advance. The UI uses 20-item pages and asks for narrower filters
at the 10,000-start limit.

Content reads use a fixed HTTPS Portal origin, verified TLS, no redirects, a
four-request semaphore, and a 2 MB response limit. An optional `SecretStr` token
is sent through the Esri authorization header only. Raw configuration, descriptions,
credentials, URL query strings, and external error details are not returned to
the frontend. Public health probes remain independent of that token.

Dependencies preserve cycles, duplicate relationships, JSON reference paths,
missing metadata, and unverified URLs. Limits: depth 3, 25 nodes, 80 edges, and
20 seconds including queue time, with explicit partial-result warnings. External
services, custom code, resources, relatedItems, reverse dependencies, and a full
organization graph remain outside scope. Access traces show one shortest path
per node; the dependency report retains every extracted edge within its bounds.

Public access restrictions follow observed sharing metadata. Named-user reports
show prerequisites only; username entry is not a user session. Group membership,
account state, service permissions, and effective access are not tested. Every
report retains `effective_access_tested=false`. Request access logging is disabled
by the startup helper so investigation usernames are not stored in server logs.

Verification on 2026-10-07: 64 backend tests passed, backend lint/formatting and
frontend lint/format/type-check/production build passed. Live anonymous search
returned zero visible indexed items. This is not proof of an empty Portal.
An isolated synthetic UI fixture verified mixed application references, a cycle,
unavailable metadata, external URLs, and public/named-user findings without
contacting the target Portal. Desktop and mobile navigation/report layouts were
inspected. Dependencies did not change; the foundation's clean dependency audits
remain the latest dependency audit evidence.

The independent finish verdict is Ship for this bounded localhost-only increment
(17/20 quality matrix), with no material finding left open. The review corrected
desktop form help wrapping, mobile evidence headings,
the unavailable-state label, path wording, and request-log privacy. The current
three sections were marked Read only; administration, sign-in, membership-aware
user checks, performance, server/data-store probes, and durable operations stay
Planned.

## Portal sign-in and local sessions increment

Acceptance: built-in Portal username/password sign-in, verified identity and
expiry, session-scoped content reads, explicit anonymous mode and sign-out,
origin/CSRF/input/attempt protection, cache isolation, security regressions,
browser verification, updated guidance/design, and a local checkpoint.

Implemented `/api/auth/session`, `/api/auth/login`, `/api/auth/logout`, and
`/api/auth/anonymous`. Credentials are exchanged only with the fixed configured
HTTPS Portal's Generate Token endpoint; Community Self verifies the token's actual
enabled account. The UI displays allowlisted account facts, role at sign-in, and
the current expiry. Any permitted Portal account can use this read-only slice;
the reported role does not authorize future administration operations.

The browser receives an opaque HttpOnly, SameSite=Strict cookie scoped to `/api`;
Portal tokens stay in a bounded backend store keyed by a cookie hash. Identity
changes rotate cookie, context, and CSRF state. Origin checks and per-session
CSRF protect mutations; login JSON is limited to 8 KiB and validation never echoes
submitted credentials. Failed attempts are limited to five per 15 minutes, with
Retry-After. The local development proxy shares that budget across browsers.

Sessions end after 15 minutes without content activity, at the earlier Portal
expiry (with a 30-second margin), or after at most one hour. Status polling never
extends the idle deadline. The expiry timestamp reflects the earlier idle or
absolute deadline; completed content requests refresh that timestamp. Logout
destroys the Console token copy, and late responses cannot return protected data
after the session ends. Backend restart ends all in-memory sessions.

All four content/investigation reads use per-request identity services with shared
request/traversal gates. They never use `CONSOLE_PORTAL_TOKEN` as a browser fallback;
that optional variable now applies to the CLI only. React query keys include the
public session context, and transitions cancel/remove previous private results.
Expired or unverifiable connections hide content and offer sign-in or explicit
anonymous recovery. Health remains independent and publicly observable.

Verification on 2026-10-07: independently rerun backend lint/format and **101 tests
passed**. Two frontend cache-isolation regression tests, lint, formatting, type
checking, and production build passed. The cache tests cover a polled expiry that
keeps the same context ID, in-flight cancellation, and account-change isolation.
Synthetic browser verification exercised invalid sign-in, verified identity,
reload, owner-to-reader switching (four to three visible items), sign-out, and
expired-session recovery after a fixture backend restart. Explicit anonymous
recovery restored only the three public fixture rows.
The sign-in screen was inspected at desktop, 643px, 390px, and 320px widths with
keyboard focus. The live configured sign-in screen was checked without submitting
credentials. Successful authentication against the real Portal remains unverified.
Dependencies are unchanged from the previous clean audits.

`CONSOLE_ORIGIN` is the exact allowed local browser origin. This is a single-process,
trusted-computer development setup. HTTP localhost omits Secure; cookies are
host-scoped across ports despite separate origin-derived names. HTTPS origins set
Secure. Shared deployment, Console permissions, durable audit/storage, SSO/MFA,
automatic renewal, and Portal-wide token revocation are outside this increment.
The next checkpoint adds real Users & Groups search; membership-aware access
evidence follows it.

The independent full review found one same-context polling/cache defect. Its
verdict pass scored that fix resolved and returned Ship for the reviewed local
slice. The fix clears expired/unverifiable content caches without refetch loops;
the expiry recovery capture contains no private rows. This is not full production
or successful live-authentication approval. The design extension is documented
in DESIGN.md and its sidecar.

## Users, groups, and roles increment

Acceptance: authenticated visible-user search and exact username inspection;
safe account facts, reported role/privileges/memberships; groups search/details
and separate paged members; permitted custom-role catalog; explicit unknown,
empty, permission, expiry, and truncation states; session isolation; browser and
regression verification; documentation and a local checkpoint.

Implemented six GET routes: `/api/users`, `/api/users/detail`, `/api/groups`,
`/api/groups/{group_id}`, `/api/groups/{group_id}/members`, and `/api/roles`.
These use documented Community search/profile/group/userList reads and the
organization's custom-role catalog. Community visibility/indexing applies; this
is not a complete organization roster. Profile membership types are accepted
only when attributed to the inspected user. Missing groups/privileges stay
unknown; explicit empty lists and bounded truncation remain distinct.

All directory reads require the verified browser session, share the existing
four-request transport gate, and retain fixed-origin TLS/size/token/late-response
controls. Usernames are encoded as a single validated path segment. Invalid
directory input receives a safe 422 with no raw input echo. Page counts must be
exact browser-safe integers. HTTP informational request logging is suppressed
to prevent outbound URLs logging searched subjects.

The frontend adds small Users, Groups, and Roles components with literal search,
exact lookup, typed account/group facts, membership tables, collapsible privilege
lists, separate member errors, and bounded pagination. All ten content/directory
query families are scoped to the current session. Anonymous transitions clear
private directory evidence even when the context ID is unchanged.

Verification on 2026-10-07: independently rerun backend lint/format and **228 tests
passed**; three frontend session-cache tests, lint/format, TypeScript, and build
passed. Synthetic browser checks verified 26 owner-visible/25 reader-visible
accounts, user/member pagination, lookup and evidence omissions/attribution,
role catalog, unavailable/empty results, permission denial, account switching,
logout, and directory expiry recovery after a backend restart. Public content
still showed only three fixture rows after anonymous recovery. Layouts were
inspected at 1440, 390, and 643px. Dependencies and environment keys are unchanged.

The independent full finish review returned **Ship** for this bounded localhost
read-only increment, with no material fixes. It opened all eleven supplied
captures and reviewed the new directory/session seams. The launcher/detector
remains unavailable under the shell allowlist; no detector pass is claimed.
The design comparison preserves the incumbent system and records the ordinary
extension separately.

The live configured directory gate was checked without credentials. Successful
live authentication/directory reads remain pending. This increment neither joins
directory evidence into Access Investigation nor tests effective service access;
the next goal is membership-aware sharing evidence. See [directory boundaries](directory-increment.md)
and [the finish review](directory-review.md) for the bounded verdict.

## Membership-aware access increment

Acceptance: join the selected subject's observed organization/memberships with
visible item sharing through the operator's own verified session; preserve unknown
effective access, visibility limits, anonymous behavior, and session isolation;
show subject facts and matched groups with profile/group links; bounded reads,
meaningful regressions, synthetic browser evidence, review, and a local checkpoint.

The existing `/api/access/{item_id}` route adds allowlisted `subject` facts and
per-reference matched groups, availability, and truncation. A profile's group list
reports membership for its subject; nested role attribution may remain unknown.
The item-group `admin/member/other` buckets describe the operator and are combined
only as visible shares. Exact Portal Self organization equality supports org
sharing. Explicit conflicting nonmembership excludes a positive match; absent,
empty, unavailable, or truncated evidence never becomes a definite named-user denial.
Public-sharing and ownership prerequisites retain their independent evidence.

Enabled/disabled observations are separate from sharing. A reported disabled
account or evidence timeout makes the overall report incomplete. Unavailable
profile facts remain explicitly unavailable even when every observed reference
already has public/ownership prerequisites. No account is impersonated, privileges
are not evaluated, and `effective_access_tested=false` remains on every report.

The evidence phase reads one profile, at most one Portal Self, and bounded item
groups only where useful. It retains the shared four-request gate, TLS/no-redirect
boundary and 2 MiB response ceiling, adds a 15-second queue-inclusive budget to the
20-second dependency phase, and retains at most 100 unique item groups per reference.
Profile memberships keep the existing first-100 bound. Finished partial facts are
preserved, pending tasks cancelled, and session rejection/sign-out/expiry withholds
the response rather than masquerading as unavailable evidence.

Verification on 2026-10-08: root reran backend lint/format and **324 tests passed**,
including the unchanged 228 regressions and 96 new access cases. Three frontend
cache regressions, lint/format, TypeScript, and build passed. Synthetic browser
checks showed group/org matches, restricted references staying unknown, disabled
and unavailable subjects, a consistent sharing-only result, and anonymous recovery
without private profile/group facts. Six valid captures cover 1440px, 390px, and
643px layouts. The expanded content fixture has eight owner-visible, six reader-
visible, and four public items; older increment counts describe their earlier fixture.

The fresh independent finish review returned **Ship** for this ordinary local
extension, with no material fixes. Its source and six-capture review did not
independently rerun root checks or establish live Portal/keyboard behavior. The
first review was interrupted by quota and replaced with one fresh review. The
launcher/detector remains unavailable under the shell allowlist; no detector pass
is claimed. Design comparison records the incumbent system separately.

No dependencies, environment keys, or Portal write routes added. Successful live
authentication and real private membership/sharing examples remain pending. Full
service authorization, durable records, workers, and administration remain roadmap
work. See [membership boundaries](access-membership-contract.md) and
[the bounded review](access-review.md). Next implementation is step 4.

## Operation records and public collectors increment

Acceptance: private durable traces and request steps; actual public health jobs
with measured results, cancellation/new-record retries, schedules and recovery;
versioned PostgreSQL/development SQLite storage; bounded execution, redaction,
owner isolation, visible storage outages; integrated UI, meaningful regressions,
independent review, setup guidance, design comparison, and a local checkpoint.

Implemented `/api/traces`, `/api/traces/{trace_id}`, `/api/jobs`, job cancellation
and retry, `/api/schedules` creation/update, and authenticated Console self-health.
All content/investigation/directory reads record actual safe outbound spans.
Current collectors use only public Portal health endpoints; unattended authenticated
collection needs a separate credential boundary and remains future work.

The database persists jobs, schedules, leases, ordered steps, safe results, and
retention policy. Competing claim/admission and late-owner completion are guarded.
Recovery marks expired work Interrupted and replays only safe reads within bounds;
stored cancellation prevents automatic replay even after a stale recovery snapshot.
Retention, resource limits, setup, and error semantics are documented in
[operation boundaries](operations-increment.md).

Verification on 2026-10-08: root backend lint/84-file formatting and **387 tests
passed**, with eight explicit opt-in PostgreSQL skips. **Eight separate actual
PostgreSQL 17.11 tests passed**, covering migrations, a runtime identity without
schema CREATE, persistence, account isolation, claims/admission, recovery, and real
concurrency regressions. Ten frontend Node tests, lint/format, TypeScript/build,
and both dependency audits passed. The new tests preserve the prior 324 backend
regressions and use real migrated storage with synthetic outbound HTTP.

Actual fixture UI checks covered recorded reads, completed/failed/cancelled jobs,
retry history, schedule changes, restart persistence, account switching/foreign
record denial, sign-out, empty own records, and unavailable schemas. Ten valid
captures cover 1440px, 390px, and 643px. The fresh finish review returned **Ship**
for the local section with no material UI changes or recaptures required. A separate
code review found two defects; real regressions reproduced both and its verdict
pass scored both corrections **Resolved**. See [review scope](operations-review.md).

Production PostgreSQL/TLS/backups, shared sessions, Console administration roles,
authenticated collectors, live credential verification and all remaining roadmap
steps are still incomplete. No real Portal mutations or deployment occurred.
Next work is step 5, whole Enterprise inventory and independent component health.

## Enterprise inventory and health increment

Acceptance: explicit backend trust; documented Enterprise 11.4 Portal/federation,
service/folder, machine, registration and certificate reads; independent resource
observations and catalog completeness; DNS/verified TCP/TLS for configured gateways;
private durable snapshots; actual request traces; separate authenticated backend
collector identity; cancellation/expiry/privacy/bounds regressions, browser evidence,
independent review and a local checkpoint.

Implemented `/api/inventory`, `/api/inventory/latest` and `/api/inventory/collector-status`.
Interactive reads use the verified browser account; the same inventory service runs
as `enterprise_inventory` jobs/schedules with a separately configured, expiring
backend token whose exact owning account is verified by Portal every run. No browser
token is retained for unattended work. Server-token exchange occurs only after both
reported public/admin bases match backend configuration. Reported addresses can be
safe evidence without becoming authority to contact them.

Actual service runtime is separate from configured state and pooling metadata.
Registration does not establish database/Data Store connectivity; machine catalogs
do not establish Windows CPU/RAM/disk health. Certificate date validity does not
establish a deployed TLS trust chain. Unconfigured, denied, malformed and interrupted
catalogs remain explicit; completed service observations survive later budget expiry.
Inspection is bounded to 90 seconds, 120 admitted checks and 300 resources. Snapshots
retain only projected DTOs, expire after 30 days, and cap at 20 per actor/1000 per Portal.
Idle worker pruning and read cutoffs enforce age without needing a new inspection.

Verification on 2026-10-08: full backend gate **618 passed**, eight optional PostgreSQL
skips, Ruff lint/111-file formatting; a later folder-count correction passed **52 focused
tests**. Two newly added optional PostgreSQL tests were subsequently formatted and
the complete **10-test real PostgreSQL 17.11 suite passed**, with runtime schema CREATE
revoked. New proof covers actual inventory API persistence, redaction, case-sensitive
ownership, concurrent actor caps and idle expiry. Ten frontend tests, lint/format,
TypeScript and production build passed. Dependencies did not change from the clean
step 4 audits. This is focused increment evidence, not the final whole-product gate.

Actual synthetic browser workflows exercised inspection, partial/denied catalogs,
stopped service runtime, expired certificate validity, unknown OS/data connectivity,
missing gateway configuration, a real durable inventory collector, backend restart,
empty reader isolation and ended-session recovery. Nine valid final captures cover
1440px, 390px and 643px; two screenshot crop defects were replaced with explicit
viewport capture bounds without UI changes. The fresh independent UI verdict is
**Ship**, with no material fixes. Separate code review approved corrected retention,
partial observation, safe reported-address, gateway-budget, credential-lifetime and
folder-count findings, then the narrow PostgreSQL additions. Reviewers inspected
source/evidence and did not independently rerun root tests. No detector pass is claimed.

No live Portal mutations, real credentials, host changes or deployment occurred.
Trusted server/gateway bases, network/CA trust, permitted live admin reads and separate
backend collector credentials still require setup. Standalone Server authentication,
OS agents and deeper Data Store health are not supplied by this increment. Steps 6–13
remain unfinished. See [inventory boundaries](inventory-increment.md) and
[independent review scope](inventory-review.md). Next work: Monitoring and Logs Center.

## Monitoring and Logs Center — historical foundation checkpoint

Step 6 is unfinished. Implemented backend readers query bounded Portal/Server logs,
project private diagnostic patterns and group them; existing Server report catalogs,
definitions and data are read without creating or modifying reports. A configured
Server must match exactly one current Portal registration by public and admin bases
before scoped token exchange. Registration discovery never creates a destination.
At that foundation checkpoint these services were not yet wired to routes or UI.
The connected read/UI increment is now described in monitoring-increment.md;
fixed log/report collectors are now described in monitoring-collectors.md;
scheduled database/host collection remains unfinished.

Log reads retain completed pages after later failures, preserve same-page repetitions,
stop on nonadvancing cursors and flag ambiguous timestamp-boundary overlap. Three pages,
600 scanned rows and a 24-hour query window bound each source. Subject/service/request
filters remain out of result text and traces. Fixed diagnostic sentences classify
symptoms, not root causes or original log messages. Server elapsed milliseconds are
documented; Portal elapsed units remain unverified.

Report selection resolves an opaque reference against a fresh bounded catalog; returned
metric/resource pairs must match the observed definition. Numeric values must be finite,
nonnegative and correctly integral for counts. Null/invalid values remain missing;
slice timestamps mark endings. Requested aggregation minutes are informational and
never become an invented bucket duration or request rate. Response-time values retain
their native seconds: Esri's existing-report example plots raw query values in seconds,
consistent with11.4 Manager's average/maximum response statistics. Report metadata,
names and resource paths are withheld. Limits retain
useful partial evidence: 100 report definitions, 40 series, latest 288 slices.

Verification on 2026-10-08: **718 backend tests passed**, ten optional PostgreSQL skips,
Ruff lint and 122-file formatting clean. The 99 monitoring cases compose the actual
InventoryClient and SessionStore against synthetic remote HTTP only. They cover exact
trust/token boundaries, source/component filters, privacy sentinels, huge integers,
null/nonfinite samples, page multiplicity, malformed/denied sources, report identity,
missing/extra/large series and sign-out. Independent source review corrected log
number/filter/multiplicity, large-definition retention, Unicode and ambiguous-registration
defects; the final narrow corrections were cleared source-only. No frontend or schema changed,
no new dependencies, no live access or mutations, and no complete monitoring verdict.

Next: protected source-selection/query routes with actual traces and total budgets;
Logs/Monitoring pages; session-bound live tail; durable private log/metric retention,
rollups and real collectors; Windows/database/IIS/Data Store sources with separate
pre-contact authorization. Portal elapsed-unit and supported wait-metric verification remain.
The later diagnosis, alerts, governed administration and deployment roadmap is unchanged.
See [acceptance contract](monitoring-acceptance.md).

## Ownership

| Boundary | Location | Responsibility |
|---|---|---|
| External communication | backend/app/clients | Read-only ArcGIS calls and interpretation |
| Health domain | backend/app/health | Models, aggregation, caching |
| Content domain | backend/app/content | Search, safe item details, reference extraction |
| Dependency domain | backend/app/dependencies | Bounded graph traversal and paths |
| Access domain | backend/app/access | Sharing findings and explicit access limits |
| Authentication | backend/app/auth, clients/portal_auth | Session lifecycle, cookie/origin/CSRF boundary, fixed Portal sign-in, identity-scoped read construction |
| Directory domain | backend/app/directory, clients/directory | Safe profile/group/member/role contracts, bounded mapping, identity-scoped reads |
| Operations and storage | backend/app/operations, storage, migrations | Private records, jobs/schedules, claims/leases, retention, versioned database schema |
| Public collector | backend/app/health/collector | Bounded actual probes, progress and safe measured results |
| Inventory domain | backend/app/inventory | Explicit target registry, bounded observed catalogs/health, private snapshots and separate collector credentials |
| Monitoring domain | backend/app/monitoring | Private bounded log/usage readers, configured-registration resolution, retained collections/tail, native service history, fixed log/report and metric collectors, and granted database/agent transport |
| Read-only local agent | backend/app/agent | Configured Windows volume/CPU/memory and reparse-aware bounded IIS reads; independent authentication, no deployment or write endpoints |
| API | backend/app/api | HTTP routes and dependencies |
| Runtime configuration | backend/app/core | Validated backend settings |
| Frontend data access | frontend/src/api | Typed Console API requests |
| Health lifecycle | frontend/src/features/health | Query hook and health components |
| Connection UI | frontend/src/features/auth | Sign-in, verified identity, expiry/recovery, scoped cache lifecycle |
| Directory UI | frontend/src/features/directory | Visible user/group search, exact profile lookup, memberships, members, custom roles |
| Operations UI | frontend/src/features/operations | Account-scoped history/steps, collector controls/schedules and Console self-health |
| Inventory UI | frontend/src/features/inventory | Five protected sections, shared explicit inspection, private snapshot and evidence disclosures |
| Monitoring UI | frontend/src/features/monitoring | Explicit source reads, native-unit timelines, private UTC usage history and saved collections, session-bound tail, exact database counters and Windows/IIS evidence |
| Content and investigation UI | frontend/src/features/content, dependencies, access | Filters, details, evidence lists, sharing reports |
| Navigation and layout | frontend/src/layout | Shared application shell |
| Feature catalog | frontend/src/config | Sections and honest readiness status |

## Overview surface

Mode: Operate. The first viewport must show the current observed status, the scope
of checks, an endpoint results table, and a clear connection recovery action.
Use English product labels initially, consistent with the ArcGIS terminology in
the specification. Arabic localization remains open.

## Direction contract

THESIS: An evidence-first operator workspace where observed endpoint results and
unconnected capabilities are immediately distinguishable.

OWN-WORLD: White work surface, slate navigation, blue action color, restrained
semantic status colors, Segoe UI, consistent small icons and thin table rules.

STORY: Identify what was checked, inspect its evidence, navigate to the responsible
section, and connect the remaining environment as later increments arrive.

FIRST VIEWPORT: Persistent navigation at left, environment and read-only indicator
above the workspace, a compact status summary and refresh action, an endpoint
table, then coverage and next-step information. On mobile, navigation opens as a
drawer with the same task order.

FORM: Direct implementation of the authorized administration workspace. The
Impeccable launcher is unavailable under the shell allowlist; no concept seed or
standing workflow preference is recorded. No generated raster assets are needed.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish
review, the verdict, DESIGN.md, and every shipping raster carrying its provenance.
