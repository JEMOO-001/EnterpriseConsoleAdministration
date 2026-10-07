# Access Investigation design evidence

Recorded 2026-10-08 for the membership-aware Access Investigation increment.

## Scope and outcome

This is an ordinary extension of the existing **Operate** surface. The finished
implementation preserves the incumbent Evidence Workspace: compact operator
typography, white bordered work panels, a pale canvas, blue actions, and readable
semantic findings. No replacement identity, approved visual composition, or
durable design-system change was authorized.

The comparison found no material design-system change needed for this increment.
`DESIGN.md` and `.impeccable/design.json` are preserved. This evidence document is
the only file written by the documenter; it does not introduce normative tokens,
component rules, raster assets, or motion.

## Evidence inspected

The shipped Impeccable documenter role and `reference/document.md` guided this
comparison. Product and behavior context came from `PRODUCT.md`,
`docs/access-membership-contract.md`, and the project development guidance.
The incumbent system was checked against `DESIGN.md`,
`.impeccable/design.json` metadata and relevant specimens, and
`frontend/src/styles/tokens.css` and `global.css`.

Finished source inspected:

- `frontend/src/features/access/AccessPage.tsx`
- `frontend/src/features/access/AccessSubjectEvidence.tsx`
- `frontend/src/features/access/AccessTrace.tsx`
- `frontend/src/features/dependencies/InspectionForm.tsx`
- `frontend/src/styles/content.css`

All six supplied images were opened and visually inspected. They are local
synthetic review evidence outside the repository, not shipped assets or live
Portal observations. Their directory is
`C:/Users/RTX/.codex/visualizations/2026/10/07/01a1163d-1034-7610-b0fb-b929ec5e8239/`.

| Exact image inspected | Observed evidence |
| --- | --- |
| `access-membership-desktop.png` | Signed-in fixture; side-by-side form fields; neutral verdict; reported enabled subject, organization, and two memberships; profile action; organization and matching-group prerequisites; limitations. |
| `access-membership-mobile.png` | Same reported-subject evidence with stacked form fields, full-row inspection action, stacked fact labels and values, and wrapping path evidence and group links. |
| `access-membership-user-643.png` | Intermediate 643px capture using the mobile shell and stacked fields/facts while preserving the same report order and profile action. |
| `access-membership-disabled-mobile.png` | Reported disabled subject and separate amber account-state notice; observed sharing facts remain in the trace, including a matching-group link. |
| `access-membership-unavailable-desktop.png` | Selected profile unavailable to the current account; explanatory unknown evidence instead of invented account, organization, or membership facts; no profile action. |
| `access-membership-anonymous-mobile.png` | Anonymous visibility and sign-in guidance for subject memberships; public-sharing evidence remains visible; unavailable private references retain neutral findings. |

## Comparison with the incumbent system

| Aspect | Finished implementation and comparison |
| --- | --- |
| Palette and material | The subject panel reuses `--surface`, `--ink`, `--muted`, `--line`, and `--radius`. The account warning uses the existing amber pair (`#805008` / `#fff2d9`); matching groups inherit action blue (`#165ec7`). White panels, thin rules, and tinted scope/limitations retain the existing flat material. No shadow or new color primitive is required. |
| Type and shapes | The shared Segoe UI stack remains unchanged. Page and section headings retain the incumbent 28px/25px and 16px roles; subject names use 13px semibold text and facts use 12px text. Existing 12px panel, 8px notice, 7px control, and 5px finding radii remain sufficient. No new font or display treatment is introduced. |
| Reading order | The form precedes the identity-scope notice, neutral verdict, selected-user evidence, dependency-path trace, limitations, and inspection metadata. The subject panel explains the facts used by the following comparison; it does not turn the whole verdict green. The trace retains paths, item titles, labeled findings, evidence, and next steps. |
| Layout and density | The new subject panel matches the verdict's 22px by 24px padding, fine border, panel radius, and 30px separation. Ruled definition-list rows pair a 160px label column with a flexible value column. Membership links are a compact list within the relevant trace entry rather than a new card system. |
| Mobile adaptation | At the incumbent 800px breakpoint, the form fields stack, the action fills its row, report panels use 20px padding, and subject facts become a single column with a 6px label/value gap. Trace markers remain 34px and the evidence column retains `min-width: 0` and wrapping. The inspected mobile and 643px captures retain the report's reading order. |
| Status and interaction | Text carries each state: reported enabled/disabled, not reported, unavailable profile, sign-in required, sharing prerequisite allows, and not established. Outline icons and color reinforce the labels. The observed profile and matching-group actions reuse ordinary links and shared focus styling. No new raster asset or motion is needed. |

The existing Labeled Status, Flat Surface, and Verified Context rules remain
applicable. Source retains native form constraints and help connected through
`aria-describedby`. The disabled-account notice uses `role="status"`; source
and screenshots support that treatment, without constituting a keyboard or
assistive-technology interaction test.

## Reported facts and distinct states

The selected username is the investigation subject. The operator's own Console
session supplies the visible Portal evidence; this UI does not impersonate the
subject or test a subject session.

An observed profile produces a panel with reported account state, organization
ID, usable membership count, notes, and an evidence timestamp when present.
Missing source values say “Not reported.” A truncated count identifies usable
groups and limited evidence. The profile action appears only for an observed
profile and targets exact username inspection through the existing user route.

Matching reported groups appear inside the relevant dependency step and link to
the existing group inspection route. Public and organization-sharing facts keep
their own evidence. A reported disabled account adds a separate account warning
and an incomplete overall prerequisite result; the UI still displays observed
sharing prerequisites for reference.

Unavailable subject evidence displays a visibility explanation and notes instead
of a fabricated enabled state or zero memberships. Anonymous subject evidence
offers sign-in guidance and does not present directory facts. These states stay
separate from a proven sharing restriction or effective denial.

The verdict and limitations explicitly state that effective user access has not
been tested. A positive membership or organization match establishes a sharing
prerequisite only. Account sign-in, privileges, user sessions, application
resources, and service security remain outside this report.

## Verification provenance and limits

The root task reported a fresh independent finish review with a **ship**
disposition: persistence passed, incumbent type/material/ground and reading
order matched, mobile adaptation passed, and no material fixes were requested.
The root also reported that the backend/source correctness and security review
found no actionable defect. Those review results are inherited evidence, not
new execution by this documenter.

The root task reported these completed gates:

- 324 backend tests, backend lint, and backend format checks.
- 3 frontend cache tests, frontend lint and format checks, type checking, and a
  production build.

This documentation pass compared source and the six synthetic screenshots. It
did not perform live Portal sign-in, computed-style sampling, keyboard or
assistive-technology interaction testing, or an independent rerun of the gates.
Valid credentials and real private item/group examples are still required for
live integration verification.

The Impeccable launcher and detector were permanently blocked earlier in the
task. They were not retried or bypassed in this pass. No detector pass is claimed.

## Existing drift left unchanged

The incumbent sidecar's inspection-form specimen retains earlier username-help
wording (“A username evaluates visible sharing prerequisites”), while the
finished form now describes signing in to compare reported memberships and
explicitly disclaims subject-session testing. Its extraction metadata still
references the earlier access-fixture screenshot pair and authentication
documentation merge. These are historical specimen/provenance differences,
not a newly approved system rule or a current membership screenshot record.

No material palette, typography, shape, or elevation drift was established by
the inspected extension. The older specimen and provenance were reported here
without repairing them, because this pass authorizes only this evidence file.
No defect or one-off feature layout was canonized into `DESIGN.md` or its sidecar.
