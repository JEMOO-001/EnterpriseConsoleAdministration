# Directory design evidence — 2026-10-07

Mode: Operate. This is an ordinary read-only extension of the incumbent Console,
with Users, Groups, and Roles subordinate to its administration workspace.
It introduces local page composition rather than a new visual world or a durable
system change. Optional enhancements remain deferred.

## Evidence checked

- Read `PRODUCT.md`, `DESIGN.md`, and the existing `.impeccable/design.json`.
- Read the Impeccable document reference and project development instructions.
- Direct source inspection covered directory navigation, search, user/group
  tables, account facts, privilege disclosure, session boundary, and query hook;
  `directory.css`, shared tokens, content styles, and the settings fact-row styles.
- Checked typed directory API contracts/client and the shared session-cache seam.
- Opened the supplied desktop users, mobile users, mobile account profile, and
  restricted mobile group captures. These four captures contain complete relevant
  content and readable synthetic-data labels; no blank or malformed regions appear.
- The separate [finish review](directory-review.md) inspected all eleven supplied
  captures and records `disposition: ship`, with no material fixes.

## Inherited visual patterns

- White work surfaces on the pale canvas, slate navigation, blue actions and links,
  Segoe UI, outline icons, and thin rules preserve the incumbent appearance.
- Search reuses the inspection form and primary/secondary buttons. Result tables
  reuse the bordered scrolling region, table hierarchy, linked titles, secondary
  account text, and neutral sharing labels. Empty and unavailable states retain
  the existing readable heading, explanation, and recovery patterns.
- Identity and read-only scope stay adjacent to evidence. Missing facts say
  “Not reported”; an empty response remains distinct from unreported evidence.
- Account facts reproduce the settings definition-list pattern: muted labels,
  ruled rows, breakable values, and the same restrained white panel treatment.
- The directory stylesheet declares no new color or font-family tokens, shadows,
  or raster assets. Its literal type sizes and weights use the incumbent hierarchy.

## Local composition

Users/Groups/Roles are route links in a named navigation region. A blue underline
and text identify the current section; these links inherit the shared focus style.
The search separates indexed lookup from exact-username inspection with explicit
actions and linked help. Account, membership, privilege, and group-member evidence
remain separate sections instead of implying a complete account assessment.

Account/group panels keep the existing 880px maximum and 25px interior padding.
Fact rows use a 210px label column with a shrinkable value column. At the inherited
800px drawer breakpoint, facts stack with a 7px gap, panels use 20px padding, and
heading actions fill the available row. Privileges use native `details`/`summary`
within thin rules; custom-role entries use a ruled list rather than a new card type.
Directory tables retain a 650px readable minimum and wrap long cells within 36ch.

## Width and verification limits

Direct image comparison covered supplied 1440px and 390px viewport captures.
The root implementation checks and finish review also covered the 643px user panel.
Mobile tables remain inside their scrolling regions and account values stack.
No 320px runtime capture or independent live computed-style sampling was performed
for this documentation pass; source rules and screenshots are the available evidence.

Root-reported checks passed: backend lint/format and 228 tests; three frontend cache
tests, lint, format, TypeScript, and production build. Synthetic owner/reader checks
covered visibility, exact profiles, permissions, paging, logout, and expiry.
The configured live target was checked without credentials at the anonymous gate.
Successful target authentication and authenticated directory reads remain unverified.
The launcher/detector was blocked by the shell allowlist and has no pass verdict.

## Drift and preservation

No material incumbent visual drift was found in this bounded comparison.
The design document and sidecar describe the inherited system through authentication;
this report records the directory composition without extending their token catalog.
`DESIGN.md` and `.impeccable/design.json` were preserved: their scoped Git diff and
status were empty before and after this documentation write. This pass changed only
`docs/directory-design-evidence.md`; it changed no source, tokens, or specimens.
