# Windows network checkpoint: independent review

Reviewed by Codex on 2026-10-20. Claude Opus 5.5 High implemented every product,
test, runner and feature-documentation change in this checkpoint. Codex prepared
the scoped assignment, reviewed the design and diffs, sent correction briefs and
independently ran validation. Codex did not implement production or test fixes.

## Scope and design

The human approved the exact source/test/guidance manifest in
[the implementation brief](claude-windows-network-implementation-brief.md).
Claude session `cbef5757-ff41-4938-bb35-5d5d5c1a9013` used actual
`claude-opus-5-5`, requested effort `high`, and the signed-in first-party account
(`apiKeySource: none`). No permission bypass, paid API switch or reset was used.
Phase A had Read/Glob/Grep only and reported `readOnlyViolation: false`.

The accepted design reads up to eight explicitly configured interfaces through
GUID-to-LUID resolution and GetIfEntry2, without enumeration. It validates the
native identity and fixed-width row layout, returns six exact unsigned-64 decimal
counter strings, and preserves independent unavailable/zero states. It extends
the existing fixed agent read, exact grants, TLS, retention and capture views.
Native identity stays agent-local. Legacy payloads reopen; disabled networking
does not add a field to the old agent wire shape. Configured network enablement
requires upgrading the Console first. No rate, host total or continuity is inferred.

## Review and corrections

- Accepted the supported Pydantic serializer wrapper for omitting an empty new
  field. Agent-app/Console/reopen tests exercise the actual wire behavior.
- Accepted strict whole-response refusal for malformed network data. Valid
  unavailable interface records continue to preserve other host measurements.
- Required exact string aliases in backend configuration: coercible byte strings
  could otherwise remain in the dataclass and disagree with emitted string IDs.
  Claude added the strict construction check and four focused regressions.
- Required the empty UI to retain unknown scope instead of asserting zero configured
  interfaces. Claude corrected live and capture empty-state wording.
- Codex initially suspected JavaScript end anchors admitted final line terminators.
  Claude's new regressions passed against the unchanged parser and disproved that
  premise. The parser logic was correctly preserved; the whitespace/terminator
  regressions remain. Do not resurrect this mistaken requested code change.
- Required the configuration example to import Path and use an explicitly supplied
  operator GUID variable instead of an always-invalid placeholder string. Claude
  corrected the guide; no real GUID was introduced.

Existing test diffs add meaningful coverage without removing or weakening prior
assertions. New native tests replace only the DLL/driver boundary, and real agent,
Console, collector and migrated-storage composition is exercised. Frontend tests
check exact large values, zero, fixed messages, private-field omission, unknown
legacy data and malformed evidence. Browser-mounted behavior is not proved by
these tests. Review found no remaining demonstrated source/test blocker.

## Independent proof

- Owned backend focused run `80254`: terminal exit 0, **309 tests passed in42.35s**,
  one existing TestClient/httpx warning; Ruff and fifteen-file formatting clear.
- Frontend: **203 tests passed in579.2588ms**, lint zero warnings/errors, formatting,
  TypeScript and production build passed. Main chunk467.62kB, history95.35kB.
- Full backend owned `64610`: terminal exit0, **4,021 tests passed**,13 environment
  skips and one existing TestClient/httpx warning in510.11s; Ruff and381-file
  formatting clear. No product/test source changed during the run. This checkpoint
  is complete locally, subject to the remaining real-environment acceptance below.
- All Claude design/implementation/rework/doc runners and the focused check are
  terminal. Documentation-only final relay `71801` changed only the setup guide.
- Final author closeout owned `26476` terminated exit0 and updated only the network
  feature guide and scoped security appendix with this proof. Codex reviewed both
  exact updates; no code/test change or additional source transfer occurred.

## Remaining acceptance

Real Windows DLL/layout/counter behavior, operator GUID provisioning and mounted
keyboard/responsive/browser checks remain pending. The browser/startup restriction
was respected; no live host, Portal or SQL Server was sampled or changed. No
deployment, external notification, driver install or runtime migration occurred.
The user's monitored database is SQL Server; Console history defaults to SQLite.

This is one monitoring checkpoint. Steps6/7 remain partial and8–13 unfinished.
After the reviewed result is saved/staged and reported, wait for the next human
go-ahead. Keep the old native Goal and hourly automation paused. The existing Git
commit denial is preserved; do not retry it or claim a new commit.
