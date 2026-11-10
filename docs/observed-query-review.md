# Observed query comparison checkpoint review

Current step: finish the saved forward observed service-query comparison workflow.
The2026-10-18 human instruction requires a result report and explicit go-ahead before
the next step. The hourly follow-up is paused. This review does not complete the
rest of Monitoring, Performance or the administration roadmap.

## Local verification

- Focused backend:339 passed in85.49s, Ruff and35-file formatting clear.
- Frontend:156 synthetic tests passed; zero-warning lint, formatting, TypeScript
  and production build passed. Main bundle451.38kB; no size warning.
- Full backend11229:3,554 passed,13 environment skips, one existing TestClient
  warning in484.73s; Ruff and356-file formatting passed.
- Working-tree and staged whitespace checks: clear; no unstaged tracked changes
  remained after the scoped checkpoint was staged.

The saved fix preserves strict JSON decoding for real transport phase enum/time
values and strict Python-mode instance validation. Regression evidence includes
actual capture→saved read, six sequential captures yielding five prior samples,
failed/unknown observations, owner/case/Portal isolation, cancellation, overlapping
attempts, superseded completion, A-to-B-to-A boundaries, corruption, retention and
post-transaction clock checks. The remaining test mismatch was corrected to the
existing anonymous403/SIGN_IN_REQUIRED contract, with exact code assertion; expired
sessions still use401. No production authentication behavior changed for that fix.

## Independent local review

`cohort_finish_review` found no material issue in the reviewed models, domain,
storage, trace close/prune, API/session composition and focused test source.
It checked strict phase reopening, bounded payload selection, gate-before-trace
locks, unresolved A/B/C overlap, superseded completion, segmentation and retention
gaps. It did not inspect main.py or execute tests, PostgreSQL, browser or native
checks. Root inspected main.py's exact-current-Portal fence and exercised it through
the synthetic application API regression. Earlier independent frontend review was
also clear. These are source reviews, not live-environment acceptance.

## Approved Claude mapping review and debate

Used the [Claude Delegate skill](</C:/Users/RTX/.codex/skills/claude-delegate/SKILL.md>)
with the explicitly approved seven-file frozen mapping snapshot. No newer cohort
source was transferred. Claude Code2.1.291 completed the read-only review and its
same-session feedback exchange with actual Sonnet5.5, plan mode, Read/Glob/Grep only
and `apiKeySource: none`. Extra High (`xhigh`) was requested and accepted by the CLI;
the model did not independently identify its internal effort scale. The signed-in
first-party Claude account was verified; API/provider credential environment entries
were removed from the delegate process. No reset or credit purchase was made.

Session: `fc0007d3-ed41-4104-926e-964625c2f39a`. First run46397 completed in8 turns;
same-session reply92685 completed in1 turn. The event audit shows exactly the seven
approved Read paths in the first run; the reply used no new reads. The isolated
snapshot is not a Git checkout, so the relay's Git tripwire had incomplete coverage.
This is not a claim of full filesystem integrity or executable-copy verification.

Claude initially suggested service-scope wording, redundant-map declaration
rejection, more mutation-position tests, test naming and conditional validator-body
handling. Root challenged their materiality against the supplied fixed unknown
fields, scoped guide, single permitted mapping kind and missing shared-client
context. Claude's final triage withdrew the redundant-config finding and classified
the others as optional coverage/wording or unreviewed assumptions. Final verdict:
no demonstrated correctness/security blocker in the seven files; keep the explicit
same-name mapping. Automatic discovery/fallback remains rejected; broader explicit
administrative identities would require real evidence and a separate design.

The snapshot contains redacted token-expression placeholders. Claude could not
review token flow, executable integrity, the shared client/resolver, normal query
consumer or frontend, and did not run tests or open Esri references. Root's local
source inspection and synthetic gates provide the separate executable evidence;
the scoped Claude review is not a review of the new cohort implementation.

Artifacts are under the allowed visualization workspace:
`claude-lifecycle-mapping-review-20261018` and
`claude-lifecycle-mapping-review-reply-20261018`. No Portal runtime data, real
credentials, .env files, browser/session data or broader source were transferred.

## Remaining acceptance

Mounted React interaction, keyboard/responsive inspection, actual PostgreSQL races,
real Enterprise11.4 wire/privilege compatibility and deployment verification remain
pending under the recorded environment/tool boundaries. No live Portal mutation,
runtime schema migration, deployment or host security/settings change was performed.
The next product capability must wait for the human's instruction.

Current implementation checkpoint is complete locally. Saved/staged Git changes
are the reviewable checkpoint; no new Git commit was attempted under the recorded
commit restriction. The existing follow-up remains PAUSED. This is not completion
of all Performance capabilities or the full Console.
