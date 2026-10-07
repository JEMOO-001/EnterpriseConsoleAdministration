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

### Semantic status

- **Healthy**: green ink on pale green.
- **Degraded**: amber ink on pale amber.
- **Unavailable**: red ink on pale red; the API's `down` value is labeled “Unavailable” in the interface.
- **Unknown**: slate ink on pale slate; insufficient evidence stays visually distinct from an established failure.

**The Labeled Status Rule.** A status color always travels with a readable label; the dot reinforces the label and never replaces it.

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

The implemented input is a section search within navigation: transparent against slate, light text, a thin lighter outline, and the control radius. Its surrounding icon and label remain compact. The input receives the shared visible keyboard focus treatment. This foundation has no editable settings form to extract.

### Navigation

Grouped links use outline icons, compact labels, gently rounded rows, and a filled current-route state. Planned entries include a small outlined dot plus accessible “Planned” text. Filtering can display “No matching sections.”

On mobile, opening navigation focuses its close button, traps focus, locks background scrolling, and makes the workspace inert. Escape and closing return focus to the menu button. Closed navigation is inert and hidden from assistive technology.

### Endpoint evidence table

A pale header, thin horizontal rules, secondary layer labels, right-aligned numeric cells, and an Evidence action make each result scannable. Expanded evidence occupies a tinted full-width row with a message, an optional next step, an endpoint link, and check metadata. Non-healthy results initially expand. Empty HTTP values use an em dash.

### Planned sections and connection states

Planned pages state their readiness directly, explain future capability, and offer a secondary action to the connected Health screen. Loading uses a centered status region. A failed connection or refresh uses a pale red alert; retained results are explicitly identified as the last successful check. These patterns preserve the difference between unavailable Console data, unknown endpoint health, and functionality that has not been implemented.

## Do's and Don'ts

### Do:

- **Do** pair every health color with its readable status label.
- **Do** use thin rules and tonal surfaces to separate operational information.
- **Do** preserve visible keyboard focus and the mobile drawer's focus behavior.
- **Do** keep wide tables contained and allow long endpoint strings to wrap.
- **Do** show implemented readiness and the scope of observations next to the relevant information.

### Don't:

- **Don't** present unknown health as an established healthy or unavailable state.
- **Don't** use sample metrics as live observations or make planned sections appear operational.
- **Don't** apply the Overview's exact composition as a mandatory template for every future screen.
- **Don't** turn descriptive names in this extraction into a claim of user-approved branding.

Source: `frontend/src/styles/tokens.css`, `global.css`, `console.css`, and the implemented shell, status, Health, Settings, and planned-section components. No raster assets are used by this foundation.
