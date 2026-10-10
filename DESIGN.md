---
name: Portal Console Administration
description: Evidence-first administration workspace for ArcGIS Enterprise.
colors:
  accent: "#165ec7"
  accent-hover: "#104da6"
  focus-ring: "#397dea"
  surface: "#fff"
  canvas: "#f5f7fa"
  ink: "#172838"
  muted: "#536477"
  line: "#dce3ec"
  nav: "#182c40"
  nav-ink: "#d9e5f1"
  nav-hover: "#294359"
  nav-active: "#2d4c68"
  healthy-ink: "#176542"
  healthy-surface: "#e8f4ec"
  degraded-ink: "#805008"
  degraded-surface: "#fff2d9"
  unavailable-ink: "#9d2929"
  unavailable-surface: "#fdecec"
  unknown-ink: "#4f6279"
  unknown-surface: "#eef2f7"
  control-line: "#c6d2e0"
  secondary-hover: "#f3f6fa"
  evidence-surface: "#f0f4f8"
  scope-ink: "#35506d"
  scope-surface: "#eaf0f8"
  auth-field-line: "#8494a8"
  auth-error-ink: "#a32828"
typography:
  headline:
    fontFamily: "Segoe UI, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "28px"
    fontWeight: 650
    lineHeight: 1.3
    letterSpacing: "-0.025em"
  headline-mobile:
    fontFamily: "Segoe UI, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "25px"
    fontWeight: 650
    lineHeight: 1.3
    letterSpacing: "-0.025em"
  title:
    fontFamily: "Segoe UI, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "16px"
    fontWeight: 650
    lineHeight: 1.5
  body:
    fontFamily: "Segoe UI, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.6
  body-small:
    fontFamily: "Segoe UI, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "12px"
    fontWeight: 400
    lineHeight: 1.6
  control:
    fontFamily: "Segoe UI, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "13px"
    fontWeight: 600
  field-label:
    fontFamily: "Segoe UI, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "12px"
    fontWeight: 600
  field-value:
    fontFamily: "Segoe UI, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "12px"
    fontWeight: 400
  reference-path:
    fontFamily: "Consolas, monospace"
    fontSize: "11px"
    fontWeight: 400
  navigation:
    fontFamily: "Segoe UI, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "12px"
    fontWeight: 400
  status:
    fontFamily: "Segoe UI, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "11px"
    fontWeight: 600
    lineHeight: 1.3
  metadata:
    fontFamily: "Segoe UI, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "10px"
    fontWeight: 400
  code:
    fontFamily: "Consolas, monospace"
    fontSize: "12px"
  auth-help:
    fontFamily: "Segoe UI, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.7
  auth-error:
    fontFamily: "Segoe UI, -apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.6
rounded:
  badge: "5px"
  navigation: "6px"
  control: "7px"
  notice: "8px"
  table: "9px"
  surface: "12px"
spacing:
  step-4: "4px"
  step-8: "8px"
  step-12: "12px"
  step-16: "16px"
  step-18: "18px"
  step-20: "20px"
  step-24: "24px"
  step-25: "25px"
  step-36: "36px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.surface}"
    typography: "{typography.control}"
    rounded: "{rounded.control}"
    padding: "10px 14px"
  button-primary-hover:
    backgroundColor: "{colors.accent-hover}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.control}"
    rounded: "{rounded.control}"
    padding: "10px 14px"
  button-secondary-hover:
    backgroundColor: "#f3f6fa"
  button-text:
    textColor: "{colors.accent}"
    padding: "8px 4px"
  search-field:
    textColor: "{colors.surface}"
    typography: "{typography.navigation}"
    rounded: "{rounded.control}"
    padding: "9px 11px"
  navigation-item:
    textColor: "{colors.nav-ink}"
    typography: "{typography.navigation}"
    rounded: "{rounded.navigation}"
    padding: "9px 12px"
  navigation-item-hover:
    backgroundColor: "{colors.nav-hover}"
  navigation-item-active:
    backgroundColor: "{colors.nav-active}"
    textColor: "{colors.surface}"
  status-healthy:
    backgroundColor: "{colors.healthy-surface}"
    textColor: "{colors.healthy-ink}"
    typography: "{typography.status}"
    rounded: "{rounded.badge}"
    padding: "5px 8px"
  status-degraded:
    backgroundColor: "{colors.degraded-surface}"
    textColor: "{colors.degraded-ink}"
    typography: "{typography.status}"
    rounded: "{rounded.badge}"
    padding: "5px 8px"
  status-unavailable:
    backgroundColor: "{colors.unavailable-surface}"
    textColor: "{colors.unavailable-ink}"
    typography: "{typography.status}"
    rounded: "{rounded.badge}"
    padding: "5px 8px"
  status-unknown:
    backgroundColor: "{colors.unknown-surface}"
    textColor: "{colors.unknown-ink}"
    typography: "{typography.status}"
    rounded: "{rounded.badge}"
    padding: "5px 8px"
  health-summary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.surface}"
  endpoint-table:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.table}"
  planned-section:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.surface}"
    padding: "34px"
  content-field:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.field-value}"
    rounded: "{rounded.control}"
    padding: "10px 12px"
  inspection-form:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.surface}"
    padding: "22px"
  scope-notice:
    backgroundColor: "{colors.scope-surface}"
    textColor: "{colors.scope-ink}"
    typography: "{typography.body-small}"
    rounded: "{rounded.notice}"
    padding: "14px 16px"
  sharing-label:
    backgroundColor: "{colors.unknown-surface}"
    textColor: "{colors.unknown-ink}"
    rounded: "{rounded.badge}"
    padding: "5px 8px"
  inspection-state:
    backgroundColor: "{colors.unknown-surface}"
    textColor: "{colors.unknown-ink}"
    typography: "{typography.status}"
    rounded: "{rounded.badge}"
    padding: "5px 8px"
  inspection-state-observed:
    backgroundColor: "{colors.healthy-surface}"
    textColor: "{colors.healthy-ink}"
  inspection-state-unavailable:
    backgroundColor: "{colors.degraded-surface}"
    textColor: "{colors.degraded-ink}"
  dependency-evidence:
    backgroundColor: "{colors.evidence-surface}"
    typography: "{typography.body-small}"
    rounded: "{rounded.notice}"
    padding: "18px"
  access-verdict:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.surface}"
    padding: "22px 24px"
  inspection-limitations:
    backgroundColor: "{colors.scope-surface}"
    rounded: "{rounded.surface}"
    padding: "22px 24px"
  sign-in-panel:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.surface}"
    padding: "28px"
  portal-credential-field:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.badge}"
    padding: "10px 12px"
  sign-in-error:
    textColor: "{colors.auth-error-ink}"
    typography: "{typography.auth-error}"
  account-action:
    textColor: "{colors.accent}"
  connection-details:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.surface}"
    padding: "25px"
---

# Design System: Portal Console Administration

## Overview

**Creative North Star: "The Evidence Workspace"**

The current Console is a calm operator workspace: white surfaces carry observed results, slate navigation holds the task map, and blue identifies actions and links. Compact typography and thin rules let administrators compare endpoint evidence without decorative competition.

This document extracts the implemented foundation; the north star and color names describe its current appearance, rather than a separately approved brand identity. Reuse its visual grammar as more Enterprise sections arrive. The Overview's particular ordering of summary, results, coverage, and guidance belongs to that surface and is not a universal page template.

**Key Characteristics:**

- White work surfaces on a pale canvas, framed by slate navigation.
- Compact Segoe UI hierarchy with small outline icons.
- Thin borders and tonal separation rather than shadows.
- Explicit status labels paired with color and a dot.
- Evidence tables that scroll within their own region on narrow screens.

## Colors

The palette combines a single action blue, cool slate neutrals, and restrained semantic status pairs. The frontmatter records the actual color values.

### Primary

- **Action Blue** (`accent`): buttons, text actions, links, selection, and input caret.
- **Pressed Blue** (`accent-hover`): the primary button's enabled hover state.
- **Focus Blue** (`focus-ring`): the visible keyboard outline.

### Neutral

- **Work White / Pale Canvas** (`surface`, `canvas`): separate the working content from the surrounding application canvas.
- **Deep Ink / Slate Text** (`ink`, `muted`): distinguish primary facts from explanations and metadata.
- **Fine Rule** (`line`): table rows, panel outlines, and structural dividers.
- **Navigation Slate / Navigation Light** (`nav`, `nav-ink`): the persistent task map.
- **Navigation Hover / Navigation Current** (`nav-hover`, `nav-active`): pointer feedback and current-route emphasis.
- **Control Rule / Secondary Hover** (`control-line`, `secondary-hover`): borders shared by white controls and secondary actions, and the secondary action's pointer feedback.
- **Evidence Wash** (`evidence-surface`): the table header and expanded dependency evidence.
- **Scope Ink / Scope Wash** (`scope-ink`, `scope-surface`): identity scope notices; the wash also separates report limitations from findings.
- **Credential Rule** (`auth-field-line`): the stronger outline around Portal username and password fields.

### Semantic status

- **Healthy**: green ink on pale green.
- **Degraded**: amber ink on pale amber.
- **Unavailable**: red ink on pale red; the API's `down` value is labeled “Unavailable” in the interface.
- **Unknown**: slate ink on pale slate; insufficient evidence stays visually distinct from an established failure.
- **Sign-in Error** (`auth-error-ink`): readable inline failure text below the credentials, without recoloring the field or suggesting an endpoint health verdict.

**The Labeled Status Rule.** A status color always travels with a readable label; the dot reinforces the label and never replaces it.

Sharing labels use the neutral Unknown pair. Dependency metadata observed and sharing prerequisite allows use the green pair; inspection unavailable and public sharing restriction use the amber pair. Unverified and not established stay neutral. These labels retain their own meaning; a green prerequisite is not proof of effective user access.

## Typography

**UI Font:** Segoe UI, with platform sans-serif fallbacks.
**Code Font:** Consolas, with a monospace fallback.

The hierarchy is compact and suited to repeated scanning. Page titles use a heavier, slightly tightened form; descriptions and evidence use regular weight. There is no separate display face.

### Hierarchy

- **Headline:** page title; the `headline-mobile` role replaces its desktop size at the drawer breakpoint.
- **Title:** section and panel headings.
- **Body / Body Small:** page descriptions and explanatory evidence; paragraphs generally stop at a readable measure (72ch).
- **Control / Navigation:** action labels and the task map.
- **Status / Metadata:** concise badges and supporting timestamps, layer labels, and units.
- **Code:** endpoint identifiers and check references; long strings can wrap.
- **Field Label / Field Value / Reference Path:** semibold form labels, regular-weight values, and smaller monospace configuration paths; paths wrap anywhere instead of truncating evidence.
- **Authentication Help / Authentication Error:** session guidance with a more open line height, and a slightly larger inline sign-in alert. Credential labels use the Control size and weight; credential inputs inherit the UI font instead of declaring a new input size.

**The Comparable Numbers Rule.** Counts and numeric table cells use tabular figures; response time and HTTP values align right.

## Layout

The desktop shell pairs a fixed navigation column (252px) with a flexible workspace. The environment bar anchors the workspace above a centered content region with a maximum width (1470px). Standard content padding is generous enough to separate groups (37px 36px 42px), while individual table rows and controls remain compact.

Spacing uses small repeated steps for labels and controls, medium steps for panel interiors, and larger gaps between task groups. The Overview currently uses a two-column lower region (1.4fr / 1fr); other screens choose a layout appropriate to their own task.

### Responsive behavior

- At wide desktop sizes (`min-width: 1600px`), content receives more top breathing room (46px).
- At intermediate sizes (`max-width: 1150px`), workspace padding becomes tighter (28px 24px), the environment version is hidden, and the Overview's lower region stacks.
- At the drawer breakpoint (`max-width: 800px`), navigation becomes an off-canvas panel (264px), the workspace uses the full width, page actions stack below the title, and settings label/value pairs stack. Content padding becomes (26px 20px).
- At very narrow sizes (`max-width: 390px`), horizontal content padding reduces (16px); the Portal action retains its icon while its visible text is hidden.
- The supported document width starts at (320px). On mobile, the endpoint table keeps a readable minimum width (530px) and scrolls inside its bordered region. Its hidden column label remains positioned relative to that region.
- Content inventory uses the same contained table region with a wider minimum (650px). Item titles wrap within a readable measure (36ch); dates remain on one line.
- Content filters wrap with a shared gap (16px). At the intermediate breakpoint, ordinary labels take a (40%) basis, search takes (60%), and the submit action takes a full row. At the drawer breakpoint, filters and inspection fields stack; inspection actions fill the row and form padding reduces (18px).
- At the drawer breakpoint, reference list rows become vertical with a smaller gap (7px); dependency headings and pagination wrap, path text stays breakable, and report panels reduce padding (20px). Access trace markers remain fixed while their evidence column shrinks and wraps.
- The sign-in panel and its footnote have a narrow maximum width (560px). The panel uses padding (28px), reducing to (20px) at the authentication breakpoint (`max-width: 640px`); the stacked credential fields keep the panel's available width.
- The account link in the environment bar truncates long usernames within a maximum width (200px). At the authentication breakpoint it narrows (130px) and hides the visible “Signed in:” prefix, while its accessible name still identifies the account.
- Connection details reuse the settings container (maximum width 880px) and its existing stacked mobile label/value rows. Session-ended recovery keeps a maximum width (680px); its actions wrap with a gap (12px) instead of widening the workspace.

**The Contained Evidence Rule.** Wide evidence tables scroll inside their own region; they do not widen the application document.

## Elevation & Depth

The foundation uses no box shadows. Depth comes from white panels against a pale canvas, thin borders, a darker navigation plane, and lightly tinted evidence or guidance regions. The mobile navigation backdrop dims the workspace while the drawer is open.

**The Flat Surface Rule.** Reuse borders and tonal separation for work surfaces; the current system does not depend on shadow elevation.

## Shapes

Panels use softly rounded corners from the `surface` token. Controls, navigation items, badges, and table containers use smaller radii from their corresponding tokens. Structural lines are thin (1px). Circular dots and outline icons provide compact state cues; they are not substitutes for text.

## Components

### Buttons

Compact actions use a modest control radius, semibold text, and a small outline icon when it clarifies the task. Primary actions use Action Blue; secondary actions use a white fill, slate text, and a cool border. Enabled hover changes the fill without movement. Text actions use blue text with a small chevron. All keyboard focus uses the shared outline (3px) with an offset (3px).

A disabled refresh button reduces opacity (0.65), shows the waiting cursor, and communicates checking or the remaining cooldown in its label. The checking icon rotates (1.4s, linear, infinite); reduced-motion preference removes that rotation. There are no general hover transitions or animated drawer transitions in the current implementation.

### Status badges

A compact tinted capsule pairs a small circular dot (6px) with Healthy, Degraded, Unavailable, or Unknown. These are informational, not interactive chips. Reuse the semantic pair as a unit.

### Cards / Containers

The health summary, loading region, settings container, and planned-section container share a white surface, a fine border, and the larger panel radius. A tinted footer or inset evidence region separates contextual explanation from primary results. These containers have no decorative hover state.

### Inputs / Fields

The navigation search remains transparent against slate, with light text, a thin lighter outline, and the control radius. Content filters and inspection fields instead use a white fill, dark text, the Control Rule border, and the same radius. Their persistent labels are compact and semibold, separated from controls by a small gap (7px); placeholders use muted text. All fields and native selects receive the shared keyboard focus treatment. These content controls have no custom hover or invalid field style.

Content filters expose search, owner, item type, and sharing, followed by a Search items action. The reusable inspection form uses a bordered white panel and an item ID field with native required, pattern, and length validation. Access adds an optional username. Help text is connected with `aria-describedby`; the username explanation states that only visible sharing prerequisites are evaluated. Busy submission disables the primary action; inspection changes its label to “Inspecting…”.

### Navigation

Grouped links use outline icons, compact labels, gently rounded rows, and a filled current-route state. Planned entries include a small outlined dot plus accessible “Planned” text. Filtering can display “No matching sections.”

On mobile, opening navigation focuses its close button, traps focus, locks background scrolling, and makes the workspace inert. Escape and closing return focus to the menu button. Closed navigation is inert and hidden from assistive technology.

### Endpoint evidence table

A pale header, thin horizontal rules, secondary layer labels, right-aligned numeric cells, and an Evidence action make each result scannable. Expanded evidence occupies a tinted full-width row with a message, an optional next step, an endpoint link, and check metadata. Non-healthy results initially expand. Empty HTTP values use an em dash.

### Planned sections and connection states

Planned pages state their readiness directly, explain future capability, and offer a secondary action to the connected Health screen. Loading uses a centered status region. A failed connection or refresh uses a pale red alert; retained results are explicitly identified as the last successful check. These patterns preserve the difference between unavailable Console data, unknown endpoint health, and functionality that has not been implemented.

### Identity scope and request states

A pale blue notice pairs a shield icon with the identity scope and “Read only”; the explanation stays adjacent to the results. Inventory scope explains indexed visibility, while item and inspection scope explains the Console identity and untested user sessions and external services. Notices are informational and have no hover state.

Content and investigation requests use a compact loading line with `role="status"` and the shared rotating refresh icon. Failures use `role="alert"`, describe the unavailable request, and give a retry direction. When prior data remains, the alert explicitly calls it retained evidence. Empty content and unstarted inspections use a bordered white panel with a concrete heading and next action. An empty anonymous result never establishes an empty Portal.

### Configuration reference lists and dependency evidence

Configuration references use ruled rows with a target beside a smaller muted code path. Local item targets link to details; recorded URLs remain text. On narrow screens the path moves below its target. Dependency evidence uses an ordered list of compact nodes: icon, name and depth, readable inspection state, and an Evidence action. The action names its node, connects to the evidence region with `aria-controls`, and exposes `aria-expanded`. Non-observed nodes initially expand.

Expanded evidence uses a pale inset with its message, sharing and configuration context when observed, incoming reference names and paths, and a local item details action where applicable. Repeated links and cycles remain readable as evidence. Recorded URL evidence explicitly says the URL was not fetched. Inspection bounds use an amber notice with `role="status"`; limits remain adjacent to findings.

### Access verdict and path trace

The verdict is a bordered white panel with a heading and audience context. Its text establishes sharing restrictions, consistent observed prerequisites, or missing evidence, followed by the explicit statement that effective user access has not been tested. There is no success-colored verdict panel.

The ordered access trace pairs a circular marker (34px) with a path, item heading, readable finding label, evidence, and a next step. Check, lock, or help icons reinforce the labeled green, amber, and neutral findings. Paths and titles wrap; fixed markers leave the evidence column flexible. The report finishes with a pale blue limitations panel. Trace rows and verdict panels are informational and have no decorative hover state.

### Pagination

Content pages use a named navigation region with the range and total on one side and Previous / Next secondary actions on the other. Actions disable at their bounds and while a request is fetching; the search limit produces a narrowing direction. At the drawer breakpoint the region wraps and action padding tightens (9px 12px). Specimen ranges are illustrative, not live inventory counts.

### Portal sign-in

A bordered white panel contains the configured Portal target, persistent Portal username and Password labels, and the inherited primary action. Credential fields use the stronger Credential Rule border, the smaller badge radius, padding (10px 12px), and a minimum height (42px). The vertical form uses a gap (9px), with extra separation (12px) before the second label and primary action. The primary action also keeps a minimum height (42px) and aligns to the start of the form.

The form uses native required validation, `autocomplete="username"` and `autocomplete="current-password"`, and maximum lengths (128 and 512). Keyboard submission follows native form behavior. Initial session checks, connection changes, and unverified connection errors disable both fields and submission; a connection change labels the action “Connecting…”. A failed sign-in shows a readable inline `role="alert"` using Sign-in Error ink and returns focus to the cleared password field. Shared visible focus and disabled opacity apply; there is no custom invalid-field border or decorative hover motion.

The target wraps rather than becoming an editable destination. When an account is already verified, the page title becomes “Switch Portal account” and the current username is shown. Adjacent guidance states the built-in Portal account scope, backend-held Portal token, password clearing after submission, inactivity limit (15 minutes), and maximum session duration (one hour). “Continue with public content” is an explicit text action. The footnote distinguishes Console sign-out from the separate Portal browser session and links to connection settings. Static design specimens use only fake labels and never submit credentials.

### Account action and connection details

The environment bar adds a compact blue account link alongside Read only and Open Portal. Its states are “Connecting…”, “Sign in”, “Sign in again”, and “Signed in: [username]”. The verified account links to Settings with an accessible name identifying the username; signed-out and expired states link to sign-in. A truncated visible username keeps the full account identity in the accessible name. Links inherit underline-on-hover and the common focus outline.

Settings places Console connection details in the existing ruled definition-list container. The rows identify Access, Verified account, Portal role at sign-in, Organization ID, Session expires by, and Idle timeout when their source values are present. Missing organization ID says “Not reported”; status checks explicitly do not keep the session active. Switch account and Sign out of Console reuse secondary actions. Pending connection checks use `role="status"`; failed checks or sign-out use readable alerts with a retry action where applicable. Role text reports the verified sign-in snapshot and does not imply Console administration privileges. This increment remains local and read only.

### Session-ended recovery

Content and investigation routes wait for a verified session before displaying evidence. Pending or changing connection status uses a concise `role="status"` line; an unverified connection error replaces the content with “Connection unavailable”, a readable alert, and Try again. An expired session replaces the content with “Your Console session ended”, a short explanation, Sign in again as the primary action, and Continue anonymously as a secondary action. Failed anonymous recovery adds a readable alert, and the next connection check temporarily replaces the actions with the pending status.

**The Verified Context Rule.** Show identity-scoped evidence only after the current Console session is verified; expiration, connection errors, and account changes clear cached content before another identity reads.

Cache clearing also applies when an expired session retains its previous context identifier. Recovery must be an explicit sign-in or anonymous choice; previously authenticated content does not remain as retained evidence after a session ends. This session boundary differs from an ordinary failed evidence refresh within a verified session.

## Private performance evidence extension

The Performance route reuses the shared shell, ruled operation facts, ranked
step list, status labels, expandable private evidence and contained probe table.
It introduces no new visual tokens or raster assets. Native spans and wall-clock
intervals are separate facts; observed evidence and historical comparisons have
readable labels. Zero remains visible and missing measurements say Unknown.
Coverage and timeline consistency remain separate from an underlying cause.

The private chooser is paginated, refresh is explicit, and local links connect
diagnosis, traces, steps and baseline evidence. Opaque references reuse existing
code wrapping. The wide timeline has a named focusable region, table caption and
shared keyboard focus. Account changes and expired sessions hide private results.
The bounded source and four desktop/390px captures passed fresh review; contained
mobile table movement was observed. No-overflow at320px was not established.
See docs/performance-surface.md and docs/performance-increment.md for evidence
scope and remaining performance capabilities.

## Do's and Don'ts

### Browsing and named investigation selection

Access Investigation defaults to a verified signed-in username and displays the
chosen subject in the audience summary. Item changes and blank advanced username
inputs retain that choice. Public checks require the explicit advanced audience
button; an unverified or expired identity never silently selects anonymous access.
Keep the operator identity distinct from the investigated subject. Conflicting
URL audience choices are an alert and cannot start a read. Independent source
review and 66 frontend tests/lint/format/types/build passed; mounted and live proof
remain pending. Group-sharing write controls are still an unfinished workflow.

The selected 2026-10-10 correction prioritizes opening data and a short operator
flow. Search stays on the main row; optional Filters/Sort use native disclosures.
Selectors apply immediately without remounting the form or disabling the focused
select. Show all clears applied and draft values. Content cards put name, type,
owner and sharing first, Check access next, and secondary facts/actions under More.
The identity/read-only line remains visible with scope detail expandable.

Access results start with the chosen audience/item, a short overview and readable
item findings. Unknown private/group sharing requests review rather than claiming
denial. Full path/evidence/next-step and subject details remain available in native
disclosures. Mixed Arabic/English titles and path segments use bidirectional
isolation. Reuse existing tokens; no new assets, overlays or motion. Source review
and frontend gates passed; mounted keyboard/responsive proof is still pending.

Users, Groups and Content default to a bounded card grid, with a labeled native
Cards/Table view group and explicit filter/paging controls. Cards reuse existing
white surfaces, thin rules, spacing, blue links/actions and focus tokens. Titles
and long metadata wrap; definition lists identify reported facts. User/group
cards load lazily within the verified directory boundary. Privilege inspection
uses native details/summary and fetches only the expanded account.

Access and Dependencies reuse item cards as named selection controls. Audience
choices have readable names and native pressed state; the selected username stays
visible. Known-ID entry is an advanced disclosure. Sharing guidance distinguishes
reported prerequisites, effective user operations and unavailable Portal writes.
No new design tokens or assets were introduced. Source review, 53 frontend tests,
lint/format/types/build passed. Mounted/responsive/keyboard proof is pending under
the browser access block; source constraints are not visual acceptance.

### Do:

- **Do** pair every health color with its readable status label.
- **Do** use thin rules and tonal surfaces to separate operational information.
- **Do** preserve visible keyboard focus and the mobile drawer's focus behavior.
- **Do** keep wide tables contained and allow long endpoint strings to wrap.
- **Do** show implemented readiness and the scope of observations next to the relevant information.
- **Do** retain identity scope, readable findings, configuration paths, and limitations alongside evidence.
- **Do** connect inspection help and expandable evidence to their controls, and identify retained results after a failed refresh.
- **Do** keep the configured sign-in target, session limits, verified identity, and explicit anonymous option visible near the relevant actions.
- **Do** preserve native credential labels and autocomplete, readable sign-in alerts, password-field recovery focus, and visible keyboard focus.
- **Do** clear identity-scoped evidence when the session expires or becomes unverified, including when its context identifier has not changed.

### Fixed Portal read evidence

Performance reuses the ruled evidence workspace, labeled native controls, primary
blue action, operation facts and contained tables. Manual fixed reads have no
editable destination or query, and native coverage stays separate from read outcome.
Console recording status is explicitly labeled beside the fixed Portal read result,
so a completed record does not imply a successful read. History scope appears above
the controls. Source and verification bounds are recorded in
`docs/performance-surface.md` and `docs/performance-probes.md`; final status-wording
visual proof remains pending. No new tokens or raster assets were introduced.

Monitoring Usage history adds an explicit hourly comparison form and a separate
results component for average-response series. It reuses the existing native
labels, primary action, `operations-facts` grid and focusable contained table.
UTC hour labels, eligible/missing evidence, native versus capture time and unknown
continuity stay visible. Source review cleared the shared layout class correction;
mounted/responsive visual acceptance remains pending under the browser block.
No new tokens or assets were introduced. See `docs/usage-comparison.md`.

Performance adds a separate configured Server selector and explicit information
read action using existing native controls, primary buttons, ruled records and
shared evidence tables. The displayed alias and actual read outcome stay beside
the separately labeled Console recording state. Text describes the public route
as potentially including a Web Adaptor/load balancer; no direct-hop or health
color is invented. Source contracts and frontend checks passed. Mounted/manual
and responsive visual proof remain pending under the saved-page security block.
No new tokens or assets; see `docs/server-information-probe.md`.

A separate configured service selector and manual empty-count action reuse the
same native controls, record facts and shared evidence table. An observed integer
zero appears only beside a completed query; admission errors and failed queries
never become zero-count claims. Operator access, database-work and hop limits
remain explicit. Frontend34 tests/lint/types/build and independent source review
passed. Mounted/manual/responsive proof is pending under the browser block.
No new tokens or assets; see `docs/service-query-probe.md`.

The native hourly comparison also offers an explicit **Server logs for this hour**
action using its shared UTC hour, primary button and existing request-state cues.
The connected comparison is expandable and timestamped log evidence reuses Logs
Center components. Same-Server/time context, unknown service association and cause,
partial coverage and transient storage bounds stay readable. Links use only the
actual Console trace header. The verified-context rule includes this query family
and requests abort when its account/selection changes. Frontend40 tests/lint/types/
build passed; mounted/manual/responsive proof remains pending under the browser
block. No new tokens or assets; see `docs/performance-log-context.md`.

Logs Center's manual Additional filters now has a source-specific **Log codes**
control with native labels, bounded help and an explicit secondary clear action.
It appears for Portal and Server only and resets with the selected source.
Result labels use captured selector metadata, including saved collections, rather
than the current form. The existing layout, buttons, focus and evidence components
are reused; no new tokens or assets. Frontend 43 tests/lint/types/format/build passed;
Independent source review is clear; mounted/manual/responsive proof is pending.

Logs Center now adds a small manual **Current logging settings** section. Its
remote-only source selector and Read current settings action reuse existing form,
button, facts, request-state, evidence and trace-link components. Native values
include OFF/zero and explicit missing/invalid/not-applicable states. Old settings
and links are hidden during reread/error or account/source changes. There is no
polling or settings-edit control. Frontend66 tests/lint/format/types/build and
scoped Claude/root review passed; mounted/responsive proof remains pending under
the existing browser block. No tokens or assets changed. See docs/log-settings-read.md.

### Don't:

- **Don't** present unknown health as an established healthy or unavailable state.
- **Don't** use sample metrics as live observations or make planned sections appear operational.
- **Don't** apply the Overview's exact composition as a mandatory template for every future screen.
- **Don't** turn descriptive names in this extraction into a claim of user-approved branding.
- **Don't** label sharing prerequisites as effective access or make a recorded URL look like an external service check.
- **Don't** show passwords, Portal tokens, session cookies, or CSRF values in connection details or design specimens.
- **Don't** present a Portal role recorded at sign-in as a Console administration permission, or show synthetic account values as live data.
- **Don't** silently fall back to anonymous content when an authenticated session ends.

Source platform: web (React + TypeScript). Foundation sources remain `frontend/src/styles/tokens.css`, `global.css`, `console.css`, and the implemented shell, status, Health, Settings, and planned-section components. Content and investigation extraction adds `frontend/src/styles/content.css`, `frontend/src/components/RequestState.tsx`, and `frontend/src/features/content`, `dependencies`, and `access`. Authentication extraction adds `frontend/src/styles/auth.css`, `frontend/src/features/auth`, `frontend/src/api/auth-types.ts`, `frontend/src/api/auth.ts`, `frontend/src/layout/ConsoleLayout.tsx`, and `frontend/src/features/settings/SettingsPage.tsx`. The increment preserves the shared shell, incumbent tokens, and existing specimens.

Tokens and specimens derive from source; no live computed-style sampling was performed during this document merge. The authentication finish review inspected desktop (1440px), mobile (390px), the user viewport (643px), and the configured-target sign-in screen (1264px). Synthetic account switching, reload, sign-out, and expired-to-anonymous recovery were observed; the reported expiration-cache finding was resolved before the ship verdict. These local screenshots are verification evidence, not shipped assets or live account observations. Valid-credential sign-in to the configured Portal remains unverified. No raster assets are used by this foundation.
