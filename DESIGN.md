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

The explicit address check covers current metadata url plus configuration url,
serviceUrl and layerUrl fields. Its existing help explains the closed field set,
unreadable/non-comparable evidence and a possible metadata-only observation.
Arbitrary custom fields/resources/code remain unassessed. This copy uses existing
components/tokens and adds no action or automatic read; mounted acceptance remains
pending. See docs/reference-address-coverage.md for exact local proof.

Current reverse item-ID and URL matches show at most three observed paths. When
more distinct paths were observed, a muted sentence directly after that match's
path list says “Only the first three observed paths are shown.” This uses existing
list/text tokens and adds no action, automatic read or completeness claim. The
flag is observation evidence, not a count of hidden references. Mounted layout,
focus and responsive acceptance remain pending.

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
polling in the current-settings read. Frontend66 tests/lint/format/types/build and
scoped Claude/root review passed; mounted/responsive proof remains pending under
the existing browser block. No tokens or assets changed. See docs/log-settings-read.md.

Logs Center also includes **Temporary detailed logging** under that same source
selection. Small preview/status components separate source-wide impact, preserved
settings and explicit checkbox consent from request certainty and recorded evidence.
Apply is consumed on the first attempt; failures offer saved-status inspection, with
no automatic edit retry. Saved reads are distinct from explicit native rechecks.
Known scheduled pre-intent retries disable conflicting rechecks; source/settings
reads remain available. Human conflict/block labels explain attention requirements.

An internal action/source link reopens saved status after reload. Closing its view
clears only that selection, including404/account-change recovery; backend action and
recovery requirements remain. Context/source changes dispose owned browser work and
hide old evidence. Explicit mutation buttons and current-settings source controls
cannot race through the same panel. Existing colors/facts/buttons/focus styles are
reused with wrapping44px controls and a native labeled checkbox; no dependencies or
assets were added. Frontend88 tests, zero-warning lint, formatting, TypeScript and
production build passed. Source/controller/API review is clear. Mounted, responsive
and actual React/StrictMode visual proof remain pending under the browser block.

Monitoring Usage history adds **Host and database captures for this hour** beside
the existing comparison/log context. It reuses native labels/selectors, explicit
read buttons, request states and the contained evidence table; no tokens, assets
or dependencies change. Capture/read/native/Windows times are separately labeled
in UTC. Source selection supplies context without claiming a dependency, continuous
coverage or cause. Empty/partial states retain unknown values and source totals.
Account/source/hour changes hide old evidence; reread/errors withhold prior results.
Frontend97 tests/lint/format/types/build passed and source review is clear;
mounted/responsive/actual React lifecycle proof remains pending. Bounds are in
docs/metric-capture-history.md.

Recorded logging events use the selected completed UTC hour and a manual read,
with neutral stage labels and unknown source/coverage/cause interpretation. Saved
action links preserve their recorded alias even after it leaves the current catalog;
those views expose saved GET only and omit preview/apply/native-recheck controls.
Invalid or duplicate saved URL selections show a fixed error and an explicit close
control. Root/source review and frontend112-test/lint/format/types/build proof cover
the correction; mounted/responsive/lifecycle proof remains pending.

The metric-capture section adds a manual **Configured source associations** read
for the current native report resource. Only current permitted kind/alias pairs are
shown. Choosing one fills the existing capture selector; it does not read a capture
or sample a source. Any granted source can still be selected manually with its
relation unverified. UTC check timestamps, empty/error states and unknown dependency,
physical/historical relation and cause are explicit. Existing tokens/native forms/
buttons/evidence lists are reused, with no CSS/assets/dependencies. Frontend121
tests/lint/format/types/build passed; independent frontend review is clear and
mounted/responsive/real React proof remains pending.

The primary usage-hour view now offers one explicit collection with an optional
granted metric source. Existing separate controls remain under native details.
It renders a narrow validated projection: average interval separate from native
events, Console captures/native samples and own audit recording times. Semantic
contained table, UTC labels, partial/gap/truncation markers and safe status links
reuse existing tokens without CSS/assets/dependencies. Frontend131 tests, zero-warning
lint, formatting, types/build and independent source reviews passed. Mounted, actual
React and responsive proof remain pending. See docs/hour-investigation.md.

The shared hour form adds an optional **Compare only after a known change (UTC)**
field. Blank preserves the ordinary comparison. Its help explains the operator's
declared boundary, whole-hour exclusions and unknown lifecycle; the same selection
applies to separate and combined reads. Existing labeled native input, focus,
request-state and evidence styles are reused without new tokens or assets.
Frontend139 tests, zero-warning lint, formatting, types/build and independent source
reviews passed. Usage history follows the incumbent lazy/Suspense route pattern;
the final main chunk is433.08kB with a68.16kB history chunk and no size warning.
Mounted React/loading, date-input, keyboard and responsive checks remain pending.

The configured service selector includes a separate manual **Reported lifecycle
markers** view, using the same form/request-state/facts/table styles. Native event
and Console read times are distinct; order and duplicate markers are preserved.
MapServer scope and explicit mapped FeatureServer extension checks, unknown coverage/continuity and
permission/setup errors stay explicit. No automatic query or read is added.
Frontend148 tests/lint/format/types/build and independent source review passed;
mounted/keyboard/responsive proof remains pending.

The service probe also includes a collapsed **Compare with observed service
queries** action. One manual capture is followed by one owned saved-evidence read;
there is no automatic native query, retry or polling. It displays query-only Console
duration separately from cohort eligibility and a five-to-fifty-sample median.
Unknown saved evidence, exclusions and sampled-agreement limits stay explicit.
Existing semantic details/forms/facts and private performance cache family are
reused without CSS, assets or dependencies. Frontend156 tests/lint/format/types/build
and independent source review passed on2026-10-18; mounted React, keyboard and
responsive proof remain pending. See docs/observed-query-cohorts.md.

The selected-hour investigation now begins with a compact **Hour timeline** over
the existing validated projection. The service average spans the full hour as a
single neutral value. Three independently labeled lanes place record counts into
12 five-minute slots; native Server event time, Console capture time and private
Console audit recording time stay separate. A marker selects the window across
enabled lanes; activating a selected marker again clears the filter. Native
checkbox filters, **Show whole hour** and 25-record pagination
keep inspection bounded. Gaps remain above the timeline; read/coverage metadata
is available in semantic details. A missing/unverified average stays distinct
from an observed ineligible interval; genuine zero remains zero. Empty states
distinguish no evidence, hidden types, empty enabled types and an unmatched window.
Counts never imply health, rates or causation.
Reuse surface/canvas/ink/muted/line/accent tokens, 44px marker targets and global
focus indicators; a named horizontal scroll region preserves narrow-screen access.
New styles are scoped to `hour-timeline` in monitoring.css; no assets/dependencies
are added. The dedicated evidence-table class keeps its text columns left aligned
without changing other numeric tables. Approved scoped Claude review/debate and
independent local review of root's final edits are recorded in
docs/hour-timeline-review.md. Fresh frontend 164 tests/lint/format/types/build
passed; mounted/keyboard/reset/paging focus/responsive proof remains pending.

The selected-hour results now place **Resource statistics for this hour** above
the event timeline. A five-row table shows retained request/failure/timeout sums,
maximum response seconds and sampled maximum running instances with distinct
complete/partial/unknown labels. Values remain for the whole selected interval
when event-marker filters change. Expandable native evidence shows coverage and
native/missing/excluded slice counts; categories may overlap. Sampled instances
do not imply capacity or saturation. Existing semantic headings, details, table
caption, text alignment, tokens and a named focusable scroll region are reused.
Only shared 24px section spacing is added; no assets, dependencies or new requests.
Independent source review corrected the total's label to **Native slices**.
Frontend 172 tests/lint/format/types/build pass; mounted keyboard, details/focus and
responsive acceptance remain pending. See docs/hour-service-statistics.md.

**Performance → Saved query captures** automatically loads the last completed
UTC hour of the operator's private operation index. A labeled hour input changes
the selection; local recorded-alias/outcome filters and 25-row pagination refine
the loaded first 200 rows. Fixed operation outcomes remain distinct from query
results. **Open saved evidence** makes one explicit saved read; no current native
probe runs. Retired/reused aliases, time axes, truncation and unverified records
are explained at their point of use. Small list/panel/hook/saved-report components
reuse existing semantic headings, inputs, buttons, named scroll regions, table
caption, pagination navigation, RequestState and current tokens without new CSS,
assets or dependencies. A missing query stays unknown. The reservation timestamp
binds selected metadata and the saved cache identity. Frontend 181 tests, lint,
formatting, TypeScript/build and independent source review pass; mounted focus,
date-input/filter/paging interaction and responsive proof remain pending.
See docs/query-capture-history.md.

**Retained service history → Compare resources for one hour** automatically loads
the last completed UTC hour after an existing report is selected. A labeled UTC
hour input, explicit refresh, fixed metric selector and All/Top10 selector precede
a twenty-row-page table. Only complete retained values rank, including zero;
partial and unknown cells stay individually labeled in All. Eligibility counts,
scope/time limits, overlapping resources and withheld private paths are explicit.
**View evidence** opens the existing coverage/statistics view locally; the optional
deeper hour investigation remains a separate explicit action. Existing semantic
headings, table captions, named horizontal scroll regions, controls, pagination,
RequestState, tokens and spacing are reused without new CSS/assets/dependencies.
Multiple hour panels use unique accessible IDs. Frontend191 tests and source/build
checks pass; mounted interaction, focus, keyboard and responsive proof remain
pending. See docs/resource-hour-table.md.

**Hourly average ranking** extends the same table with a sixth average-response
column, a fixed metric selector option and **Show slowest 10**. The action switches
only local ranking/filter state; it does not collect or probe each resource.
Average-only resources remain browsable, zero ranks when eligible, and unknown or
incomplete averages stay unranked. **View evidence** adds a small named average
section with explicit request-weighted semantics, safe reason text and bounded
observation metadata. Existing table, controls, scroll-region semantics and tokens
are reused without CSS/assets/dependencies. Source tests/build pass; mounted
interaction, focus and responsive acceptance remain pending. See
docs/resource-average-ranking.md.

**Windows & IIS → Configured network interfaces** follows the Windows metrics
section for live and saved host evidence. It states the Windows sample time and the
number of returned configured interfaces, then uses the existing named focusable
`table-scroll` region and `probe-table` with a caption: native cumulative counter
observations, unknown reset/lifetime, not rates and never summed across interfaces.
Rows show the opaque alias, six exact counters (grouped `BigInt` text; null reads
Unknown, measured zero stays 0) and the shared evidence notes. An empty or omitted
list says network scope and evidence were not reported, never a zero configuration
count, with an explicit empty state noting that interfaces are never discovered. Retained captures list each interface beside CPU/memory. No tokens,
CSS, assets or dependencies are added. Frontend 203 tests/lint/format/types/build
pass; mounted, keyboard and responsive proof remains pending. See
docs/windows-network-metrics.md.

**Windows & IIS → Configured disk latency** follows the network section for live
and saved host evidence.
- **Header:** the Windows sample time and the number of returned configured local
  volumes.
- **Table:** the existing named focusable `table-scroll` region and `probe-table`.
  - The caption says values are observed native counter-delta means per completed
    operation. It says Unknown covers idle, first, stale, short, reset, changed,
    unavailable and unsupported evidence, with per-row reasons. Reads, writes and
    volumes are never averaged.
  - Rows show the opaque alias, observed window, exact completed-operation counts
    (grouped `BigInt`) and means in ms. Null reads Unknown, measured zero stays
    `0 ms`, and a tiny positive mean reads `Less than 0.001 ms (positive)`.
- **Footer note:** partial is incomplete, not unhealthy; complete is validated
  numbers only. A hidden reset or remapping cannot be excluded, and there is no I/O
  coverage, physical identity, saturation, health or cause claim.
- **Empty state:** says scope and evidence were not reported, and that volumes are
  never discovered.
- **Retained captures** list each volume beside network.

No tokens, CSS, assets or dependencies are added. See docs/windows-disk-latency.md.

**Windows & IIS → System handle count** follows the disk-latency section for live
and saved host evidence. It uses the existing `monitoring-evidence` section and
`monitoring-meta` line.
- **Header:** the containing Windows sample time and "whole agent host (system-wide),
  one point observation".
- **Value:** the exact count, grouped with `en-US` separators; a measured zero stays
  `0` and an unavailable count reads Unknown. The value is followed by the shared
  evidence notes.
- **Not reported:** says the count was not reported. It may require enabling the
  optional reader or an updated agent, but neither is presented as the established
  cause.
- **Footer note:** the time labels the agent sample, not the native call. The count
  is not a rate, window, capacity limit, per-process leak verdict, health state or
  cause, and it is never totalled across hosts.
- **Retained captures** show one handle line beside disk latency.

No tokens, CSS, assets or dependencies are added. See docs/windows-handles.md.

**Windows & IIS → Selected restart indicators** follows the system handle section
for live and saved host evidence. It uses the existing `monitoring-evidence`
section, `monitoring-meta` line and `settings-list` definition list.
- **Header:** the containing Windows sample time, plus "three fixed local registry
  locations on the agent host (64-bit view), checked one after another".
- **Rows:** one per fixed check, in fixed order, each with a fixed method label:
  - component servicing key presence;
  - Windows Update key presence;
  - delayed file operation value presence, marked "type and contents not examined".

  The neutral state reads "Observed: present at its fixed location in this read",
  "Not observed at its fixed location in this read", or "Unknown:" followed by the
  fixed reason. The selected-scope completeness follows the list.
- **Not reported:** says the indicators were not reported. Enabling the optional
  reader or an updated agent may be required, but neither is presented as the
  established cause.
- **Footer note:** observed is presence only, not proof of a required or beneficial
  restart and not an instruction. Not observed applies to that location at that
  read, and Unknown is never negative. Flags can be stale or set by other software,
  other restart requirements are not covered, the checks are not one atomic
  snapshot, and there is no urgency, health or cause verdict.
- **No controls:** nothing in this section implies a restart was authorized.
- **Retained captures:** each capture shows a native `details`/`summary` disclosure.
  - **Summary:** observed, not-observed and unknown counts, plus the selected-scope
    completeness.
  - **Expanded:** the same shared `settings-list` used for live results, giving that
    capture's own three fixed labels, states and fixed unknown reasons.
  - Equal counts never hide which check was affected, and current evidence is never
    substituted.
  - The fixed footer note appears once below the capture notes when any capture
    carries the indicators.

No tokens, CSS, assets or dependencies are added. See docs/windows-restart-indicators.md.

**Windows & IIS → Reported clock comparison** follows the host summary for live and
saved host evidence. It renders even when native metrics were withheld. It uses the
existing `monitoring-evidence` section, `monitoring-meta` line and `settings-list`
definition list.
- **Header:** "One agent response stamp, bound to this request, against this Console's
  UTC clock · not NTP verification".
- **Bounded:** one sentence driven by the exact bounds:
  - ahead or behind "by between X and Y", or
  - "The interval includes zero …".

  Values are exact milliseconds with three decimals: 1 µs reads `0.001 ms`, and a
  nonzero bound never reads as zero. The definition list then shows, each separately
  labelled:
  - the signed interval (agent minus Console);
  - the agent response stamp (agent clock);
  - request sent and complete response received (Console clock);
  - monotonic elapsed time.

  It closes with the native sample state (passed freshness, or withheld).
- **Unknown:** "Clock difference: Unknown." plus one fixed reason sentence and the
  sample state when known.
- **Not recorded:** for earlier results and snapshots; it is never filled in.
- **Footer note:** stable-clock assumption, face-value times, displayed precision is not
  accuracy, unverified slew/steps/honesty, and two readings are not simultaneous. No
  drift, stability, health, token-error or cause verdict.
- **Retained captures:** one clock line per host capture, independent of Windows
  values. It shows the signed interval, "includes zero" and "native metrics withheld"
  where they apply, or the unknown reason.

No tokens, CSS, assets, routes or dependencies are added. See
docs/host-clock-observations.md.

Dependency sharing compatibility (2026-10-22): the existing Dependencies report
automatically includes a small lazy settings section. Per-link evidence uses the
existing ruled dependency list and SharingBadge tokens, plain `<bdi>` item titles,
both sharing labels, concise fixed explanations and local access-investigation
links. Review findings expand on arrival; other evidence uses native disclosure.
Unknown/group/private audiences are explicit, and no success color implies live
user/service access. No new visual tokens, assets, overlays or motion. Mounted
verification remains pending under the existing browser/server restriction.

Reverse item-ID references (2026-10-22): Dependencies is now a lazy route, and it
adds a lazy **Where is this item used?** settings section.
- **Status on mount:** shows saved index status only.
- **Explicit actions:** Start, Index next page, Find where this item is used.
- **Destructive actions:** Rebuild and Delete sit behind a native disclosure with
  a labeled confirmation checkbox.
- **Results:** reuse the ruled dependency list, `<bdi>` titles, muted code paths,
  `check-meta` times and secondary paging buttons. State labels are Referenced
  now, Not observed now and Unknown now. Withheld and partial notices, and
  "Outcome unknown · Check status", are readable text with no success color.

No new tokens, CSS, assets or dependencies. See `docs/reverse-references.md`.

Service/layer address check (2026-10-24 correction): inside the same lazy
section, below the item-ID lookup.
- **Form:** a labeled address input, short help, a **How addresses are
  compared** disclosure and a secondary check action.
- **Errors:** an ordinary check failure appears in an `error-notice` directly
  below the input, and the input always links to it with `aria-describedby`.
  - Only a refusal of the address itself sets `aria-invalid` and the heading
    "Address not accepted". That means a local raw-structure or request-size
    refusal, or a server 422.
  - Availability, authentication, network and time-budget failures keep the input
    valid, with the heading "Address check unavailable".
  - The notice clears when the address is edited.
  - Index-state refusals still use the shared status notice and **Check status**.
- **Results:** reuse `dependency-list`, `dependency-node`, `reference-list` and
  `check-meta`.
  - The source title and owner use `<bdi>`.
  - Each match shows when it was saved in the index, separately from when this
    page check completed. That completion time is per page, not a per-source
    read time, and the two times are never presented as one.
  - The address is shown as `<bdi>` text, never as a link.
- **Not yet verified in a browser:** aria, focus, live-region and `<bdi>`
  behavior; Node tests cover only API and controller contracts.

No new tokens, CSS, assets or dependencies, and the section stays lazy. See
`docs/reverse-url-reference-checks.md`.

Section failure recovery (2026-10-22): routed main content can show a fixed
unavailable state with **Reload console** and **Open overview**, while persistent
navigation and the account/environment header remain visible. Uses existing
empty-state, detail-actions and button classes. Recovery is explicit; no automatic
reload/retry or raw exception text. A notice directs the operator to saved action
status before repeating any interrupted action. Mounted acceptance is pending.

### Saved public-health alerts (local foundation)

At100 recent ordinary evaluations, an active policy exposes a recovery-only
preview; a closed policy has no reserve action. The server alone verifies newer
healthy evidence. At101 recent events, explicit archive can reopen ordinary
capacity without resetting the monotonic revision. Recent/archive counts are
shown separately. No new tokens or styling are introduced.

The bounded private archive uses a separate keyed confirmation component:
exact selected IDs/count changes, protected active/latest evidence, one consumed
checkbox, explicit apply/receipt/exact durable record and local-status recheck.
Unknown replies keep the action locked; missing receipts never enable replay.
Unused archive consent is invalidated by status reload. Recent and archived
history use explicit buttons and bound paging. Copy states1000 archived records
per endpoint/10000global and that archive neither settles health nor creates a
backup. Durable unresolved-reference persistence/picker remains pending; Node
checks do not prove rendered consent/focus/keyboard behavior.

Private maintenance adds a small UTC form/recorded-window component per fixed
policy and a separate keyed schedule/cancel confirmation preview. The window
is explicitly one minute to one day, starts within seven days, and uses fixed
reason choices. UTC labels apply to the entered clock values, independent of
the browser locale. Dates accept minute/second precision. The current recorded
window is not labeled evidence of actual host work or health.

Preview copy distinguishes notification suppression from preserving alert state
and evidence. Saved evaluation history shows the exact suppression window ID.
One consumed checkbox, shared busy/unknown gates, explicit receipt/exact durable
audit recovery and local status recheck apply to maintenance too. Status reload
invalidates unused maintenance consent; account teardown clears the page-held
reference. At the100-schedule creation cap, cancellation of the existing unended
window remains available. No new tokens/CSS/dependencies or automatic evaluation.
The bounded first maintenance workflow is local; incidents and broader rules
remain pending. Rendered form/focus/checkbox/keyboard/responsive acceptance is
still pending authorized mounted execution.

Private operator incidents are a direct small child of the existing lazy Alerts
route. Separate create/member/detail/timeline/preview components keep operator
grouping and resolution distinct from underlying health. Candidate paging examines
twenty evaluations explicitly; an empty page can have a next page, limited evidence
stays unknown, and archived openings remain selectable. The creation form keeps
its identity while candidate pages are replaced so up to ten selected IDs can
span pages; stale candidates are withheld. Account teardown clears selections.

A keyed checkbox consumes consent once for exact create/note/resolve proposals.
Missing/nonterminal receipts keep unknown locked; exact durable record recovery
and status recheck are explicit, with page-held references only. Titles/notes
are escaped plain text; notes show preserved line breaks. Historical opening
verification and current private alert state are separate. Operator resolution
does not recover alerts, assert health or prove shared cause. Ordinary timeline
capacity100 retains one reserved close event; membership/title do not change.
No new CSS/tokens/assets/dependencies. Form identity, keyboard, focus, checkbox
and responsive rendering still require authorized mounted acceptance. Broader
automatic correlation/dedup/rule/channel behavior remains unfinished.

The lazy Alerts page reuses page-heading, operations-record, operations-evidence,
collector-runs, reference-list, check-meta, detail-actions and shared button/error
classes. No new tokens, CSS, assets or dependencies. The policy, active evidence,
keyed confirmation preview, durable receipt and private inbox/history have distinct
components and explicit actions. Times distinguish saved observations, local
evaluation and record-read time. The consent checkbox resets for each new preview
and is consumed on apply; uncertain replies require explicit receipt/status recovery,
with no automatic POST replay. A nonterminal/expired receipt retains an unknown
apply outcome; an expired-discard suggestion is shown only when closing is allowed.
Explicit unknown-view dismissal first re-inspects the receipt and reads current
same-account status and latest history, then requires a separately keyed literal
unknown acknowledgement. It keeps up to eight page-local unknown references,
clears the current view/records and requires a new server preview and consent.
No receipt404 or missing event proves noncommit. Read replacement revokes this
acknowledgement; failed parallel reads abort remaining siblings. The unknown
reference lifetime and eight-reference cap are stated explicitly.
Account changes unmount/abort the private controller;
effect reactivation uses a fresh local read and ignores aborted earlier replies.
No current whole-environment health, cause or external delivery claim. Automatic
incident correlation and broader rules remain pending. Node/controller checks and
source/build checks do not mount this UI; keyboard/focus/responsive/StrictMode
rendered acceptance remains pending authorized mounted execution.

### Durable saved evaluation outcomes

The private Alerts route includes an explicit recorded-outcome picker and a
reference field. Pages and exact reads are manual; no polling or apply control.
Changing the reference/page withdraws selected evidence, account disposal aborts
and clears it, and a missing or limited result leaves the earlier outcome unknown.
A new read action on an uncertain preview resolves only an exact saved proposal
and committed result; consent remains consumed and no mutation is replayed.
The copy distinguishes a confirmed save from Unknown health evidence and current
status. Existing operations/reference-list/notice tokens are reused; the component
is a direct child of the existing lazy Alerts route. Node/source/build proof does
not mount forms/focus/keyboard/StrictMode/responsive layouts; those remain pending.
See docs/alerts-durable-outcome-recovery.md for exact scope and proof.

### Private saved job failure review

The existing lazy Alerts route now includes an explicit Saved job failures
section. Load/previous/older controls use the existing operations/reference-list/
notice tokens; the component performs no mount read or polling. Historical job
failure and current component health remain separate. Only an exactly matched
owned failed trace becomes a fixed Console trace link; missing or inconsistent
trace evidence remains visibly unknown while the valid job failure is retained.
Empty/limited/capped pages never imply a healthy system or complete job history.
Replacement and account disposal withdraw earlier evidence; no notification,
retry or mutation control is added here. Gateway/body errors use fixed safe text.
Node/controller/type/build checks do not mount this section; focus, keyboard,
StrictMode, narrow-screen and rendered notice placement acceptance remain pending.
See docs/alerts-job-failure-evidence.md. The separate bounded notice workflow below
now implements explicit private failure notices; broader alert rules remain unfinished.

### Private job notices and job maintenance

A direct child of the existing lazy Alerts route adds choose-job/current-policy/
preview/literal-confirm/save/recheck controls using existing operations, evidence,
reference-list and notice tokens. There is no mount read or automatic send.
Public endpoint health and four job-kind maintenance policies stay separate.
The full historical failure and unknown trace evidence remain visible; suppression
means no new inbox entry, not a healthy system or cleared failure. Capacity and
immutable lifetime limits are stated next to the controls.

A separate preview component owns the checkbox, consumes consent on save and
shows the original reference. An unknown reply locks further actions; explicit
receipt/durable reads can resolve only the exact original proposal. Missing or
expired evidence never proves no commit. Saved notices have manual paging plus
an exact record inspector for notice or job-maintenance references after new sign-in.
Editing reference/type clears the inspected result. Current uncertain selection/
reference was initially page-held; the subsequent job-notice request journal below
now supplies explicit durable tracking and manual restoration. Other action families
still have no permanent request journal.

No CSS/assets/dependency/configuration thresholds changed. Node/controller/type/
build proof does not mount checkbox/forms/focus/keyboard/StrictMode/responsive
layouts. Those rendered checks and independent/native acceptance remain pending.
See docs/job-notice-implementation.md for exact scope and proof.

### Durable job notice request recovery

The existing lazy Alerts route adds manual earlier-request pages and exact reference
inspection using current operations/evidence/reference-list/notice tokens. There is
no mount read, polling, new visual asset or persistent client consent store.
A recorded request and a confirmed saved notice are labelled separately; missing,
old or corrupt evidence never proves a save was absent. Caps and the fact that
maintenance/other alert families are excluded are stated beside the controls.

Explicit restoration performs no request itself. An Unknown reference locks that
current action for status checking and consumes consent. Only exact positive
outcome evidence resolves it; known applied state cannot regress. Editing an
inspection reference clears the previous result. This is manual recovery, not an
automatic global gate after reload. Confirmation/keyboard/focus/StrictMode/mobile
rendered acceptance remains pending; Node/controller/type/build checks do not mount
these controls. See docs/job-notice-attempt-journal.md.

### Bounded evaluation request recovery

The existing lazy Alerts route now has a separate manual evaluation-request picker,
exact reference inspector and restore-for-status action. Existing tokens/operations/
evidence/reference-list controls are reused with no new CSS/assets. The new picker
does not read on mount; parent status activation behavior remains unchanged.

Both picker and evaluation confirmation state that request history is bounded and
can omit requests at capacity; saves and settlement remain available. An absent
record never proves an absent commit. A recorded request and a confirmed saved
evaluation have distinct headings; Unknown health is not labelled Healthy.

Restoration itself sends nothing, restores no consent and cannot replace another
current action or regress an applied result. Unknown becomes the current locked
evaluation; its locally dismissed reference moves into that view while other duties
remain. Account disposal/late reply withholding remain in the dedicated read controller.
No automatic cross-reload global gate is claimed. Node/source/type/build proof does
not mount checkbox/focus/keyboard/StrictMode/responsive layouts; these remain pending.
See docs/alerts-evaluation-request-journal.md.

### Maintenance request recovery

Endpoint and job maintenance use separate manual request pickers inside the existing
lazy Alerts route. The shared small component reuses operations/evidence/reference
styles, labelled forms, explicit paging and status/error controls; no new CSS/assets.
It reads only on explicit action. Family/account remount disposal withholds late
private replies. Confirmation and picker both disclose shared bounded history and
that scheduling/cancellation remain available when new recording stops.

A recorded request is distinct from a confirmed saved change. Missing history
never proves noncommit or current configuration/health. Restoring a bound reference
sends nothing or restores consent: Unknown locks the current matching maintenance
action, known applied cannot regress, other current duties cannot be replaced.
No global automatic gate or full historical coverage is claimed.
Node/controller/type/build checks do not mount forms/checkbox/focus/keyboard/
StrictMode/responsive layouts. See docs/alerts-maintenance-request-recovery.md.

### Archive request recovery

The existing lazy Alerts route adds a manual archive-request picker, exact ID
inspector and restore-for-status action using current operations/evidence/reference
styles. No new CSS/dependency or mount read/poll. Labelled forms, explicit empty/
limited continuation and recorded-vs-confirmed headings keep unknown outcomes
visible. Both picker and confirmation disclose2500/account/12500global incomplete
tracking and continued archive availability when recording is full.

Restoring sends no request and restores no consent, locks matching Unknown,
preserves other duties and refuses replacement/regression of known applied state.
Selected event IDs/counts and protected references remain bound. Archiving does
not mean health recovery or backup. Rendered forms/checkbox/focus/keyboard/
StrictMode/mobile acceptance remains pending; Node/source/type/build does not
mount UI. See docs/alerts-archive-request-recovery.md.

### Incident request recovery

The existing lazy Alerts incident workspace includes a manual recorded-request
picker/exact inspector, using existing operations/evidence/reference styles.
No mount read or poll. Owner-only explicit20-position pages; corrupt/empty-limited
continuation remains visible without a noncommit inference. History12500/account/
125000Console is bounded/nonblocking; creation/notes/reserved101st closing continue
at capacity without a new row. Disclose this in both confirmation and picker.
Original member evidence is labelled historical; read current incident/health
separately. Operator resolution never settles health or establishes shared cause.

Restore sends nothing and restores no consent. Unknown locks the matching current
action, another reference cannot replace it and known applied cannot regress.
Typed exact microsecond original/outcome binding and account/abort guards have
Node/source/type/build proof only:439tests plus quality/build, main497.04kB/
lazyAlerts134.40kB/reverse28.79kB/no warning. Forms/checkbox/focus/keyboard/
StrictMode/responsiveness still require authorized mounted checks. Independent/
native/consolidated/product acceptance pending. See incidents-request-recovery.md.

### Saved gateway certificate evidence

The existing lazy Alerts route adds an explicit completed-inventory-job reference
form and20-position saved-resource paging. No mount read/poll; use existing
operations/evidence/reference styles and labelled controls. Other categories
consume positions, so an empty resource page may continue. Missing/unlinked/
corrupt data remains Unknown and another snapshot is never substituted.

Show the configured target key, ORIGINAL observation time and validity dates,
with7/30day bands labelled at observation. Old normal expiry never implies current
TLS/whole-system health. No raw URL/message/cert body, new network destination,
notification or automatic action. Current/final account read guards/abort dispose/
safe errors and explicit300-resource/20-owner/1000Portal/30day storage limits.

Node444/source/type/build and327synthetic backend tests are local proof only;
main497.04kB/lazyAlerts141.23kB/reverse28.79kB/no warning. Mounted form/focus/
keyboard/StrictMode/mobile, independent/native/consolidated/product acceptance
pending. See docs/alerts-saved-certificate-evidence.md. Notice rules are separate.

### Private certificate expiry notices

The existing lazy Alerts route provides explicit saved-job/gateway selection,
policy read, preview, literal consent, one apply and receipt/exact-record recheck.
Keep selection identity stable, invalidate unused consent when its context changes,
and send no mount read, poll or automatic replay. The retained consent-reset
effect remains in place; its removal was rejected by automatic approval review.
No hook substitution or warning suppression is authorized.

Show7/14/30day notice severity at the ORIGINAL observation and the30minute saved
evidence freshness limit. Saved dates/destination dedupe do not establish a
certificate identity, current trust, health or common cause. Separate certificate
maintenance suppresses only a new in-app entry, preserves evidence and stays
cancellable at notice/history capacity. Use existing operations/evidence/reference
tokens and labelled UTC/date/reason/confirmation controls; no CSS or dependencies
were added.

Explicit20-position owned positive/request history and exact inspection remain
manual. Recorded Unknown can restore only the matching locked action; restoration
sends nothing, restores no consent, preserves other duties and cannot regress an
applied result. Missing/expired records never prove noncommit. Disclose bounded
nonblocking original history and notice100 lifetime capacity; reopening is pending.

Local proof is347synthetic backend/453Node tests, formatting/types/build and full
source review; main497.04kB/Alerts168.20kB/reverse28.79kB/no bundle warning. Lint
exits0 WITH ONE react(set-state-in-effect) warning on the retained reset. This
does not mount forms/checkbox/focus/keyboard/StrictMode/mobile. Independent/native/
consolidated/product acceptance remains pending. See docs/alerts-certificate-notices.md.

### Job notice original-history capacity

The existing manual earlier-request picker now has explicit20-position pages
through1240. Notice history remains0..100. Picker and notice confirmation disclose
NONBLOCKING1250/account/12500Console original history: valid saves may continue
at recording capacity without another history entry. Keep exact references;
missing records never prove noncommit. Original notice100/account/10000Console
capacity and no archive/reopening remain unchanged.

Retain manual restoration, consumed consent/Unknown locks and account/abort guards.
No new mount read, poll, automatic cross-reload gate or replay. Existing immutable
originals still prevent repeat requests; receipt-lifetime claims protect newer
requests even when no permanent history row is recorded. No new CSS/dependencies.

Local361backend/454Node tests plus formatting/types/build pass; main497.04kB/
Alerts168.65kB/reverse28.79kB/no bundle warning. Lint exits0 WITH ONE earlier retained
certificate consent-effect warning; its denied removal remains untouched. Mounted
forms/checkbox/focus/keyboard/StrictMode/mobile, independent/native/consolidated/
product acceptance remain pending. See docs/job-request-nonblocking.md.

### Private job and certificate notice archive

The existing lazy Alerts route now includes a separate explicit archive workspace.
Choose Job or Certificate, load counts/recent or archived20-position pages,
select1..20 exact saved notices across pages, then preview their complete positive
evidence and before/after counts. Keep labels, status, UTC dates, controls and
selection summaries in existing operations/evidence/reference tokens. No CSS,
dependency or shell layout change. This supersedes earlier notice100-lifetime/
no-reopening descriptions; historical verification remains.

Show100 recent and1000 archived per account/type separately from monotonic
all-retained revision/count<=1100. Archive reopens recent capacity while immutable
evidence, duplicate protection and unchanged10000global/type physical limits
remain. Do not imply health recovery, notification recall, backup, deletion or
moving an archived notice back to recent. Current positive-history pages extend
through1080; archive candidate/audit pages through980.

Full preview and literal confirmation precede one consumed apply. Clear unused
consent on status reload; Unknown locks this action and offers explicit receipt
or exact durable audit inspection. Original-request history/manual restoration
uses separate explicit20-position pages through2480, fixed type and exact reference.
Disclose NONBLOCKING2500/account/25000Console recording: some accepted requests
remain absent at capacity. Restoration sends nothing/restores no consent, cannot
replace another current action or regress applied. No mount read, poll, replay,
automatic cross-reload gate or Unknown-dismissal feature. Missing404/pending/
expired records do not establish noncommit.

Local387backend/465Node tests, formatting/types/build and source review pass;
main497.04kB/Alerts193.26kB/reverse28.79kB/no bundle warning. Lint exits0 WITH ONE
earlier certificate consent-effect warning. The denied reset removal/import/
hook/suppression workaround remains untouched. Node does not mount forms/checkbox/
focus/keyboard/StrictMode/mobile; independent/mounted/native/consolidated/product
acceptance remains pending. See docs/notice-archive-implementation.md.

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
