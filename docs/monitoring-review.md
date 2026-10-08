# Connected monitoring increment review — 2026-10-08

Disposition: **Ship the scoped local monitoring increment**. This checkpoint
does not complete roadmap step6 or the product. Synthetic peers exercised the
production composition; no live credentials, Portal mutations, deployment or
native host acceptance checks were used.

## Execution proof

Root ran the full backend check: **1,034 passed, 13 skipped**, Ruff lint and
162-file formatting passed (116.57 seconds). Ten skips require optional owned
PostgreSQL setup; three are explicit symlink checks. One existing Starlette/httpx
TestClient deprecation warning remains. Frontend: **16 tests**, lint with zero
warnings, formatting, TypeScript and production build passed. Both dependency
audits reported zero known vulnerabilities. These results precede later Oracle
transport/collector additions and must not be reused as their verification.

Browser proof covered explicit Portal logs and existing service reports, actual
private collection persistence, WebSocket receiving/stopped windows and trace
links, exact signed64 database counters, native Windows/expanded IIS evidence,
null versus zero, owner/reader isolation, and session expiry recovery. The source
adapters were synthetic; the Console session/store/trace/API/UI path was real.

## Findings and closure

- Retention omissions now mark saved coverage incomplete, including an empty
  aged-out result. Repeated collections remain snapshots, never summed totals.
- CPU processor-group limits remain unavailable rather than presenting one
  group's counters as whole-host utilization. Oracle partial/cleanup failures
  retain their current-container scope.
- WebSocket4401 expiry now clears the frame and shared private query cache.
- Native local-volume admission rejects nonfixed/remote/SUBST/unknown mappings
  before disk or IIS file I/O, revalidates each read, and retains pinned
  reparse-rejecting file handles. A fresh bounded security reviewer cleared this
  correction by inspecting source and synthetic regressions.
- Undefined table containers were replaced with the incumbent ruled, contained,
  named/tabbable scroll regions. Scale labels moved from shrinking SVG text to
  readable HTML. Navigation/forms use locally constrained wrapping.

The fresh finish reviewer inspected all final screenshots and current source,
marked every required UI finding **resolved**, and returned **Ship the scoped
monitoring increment**. Reviewers did not independently run root's tests or native
checks. No automated design detector pass is claimed.

## Final visual evidence

Ignored captures live under `.impeccable/review/monitoring/`:
`logs-desktop.jpg`, `saved-tail-desktop.jpg`, `logs-mobile.jpg`,
`database-desktop.jpg`, `database-mobile.jpg`, `hosts-desktop.jpg`,
`hosts-mobile.jpg`, `statistics-desktop.jpg`, `statistics-mobile.jpg`,
`statistics-user-643.jpg`, plus `expired-user-643.jpg`.
Hosts include three expanded IIS events; statistics include eight expanded
native points. The two permitted root capture rounds are complete.

Runtime document/client widths matched at375px within390,628px within643,
and1425px within1440. Overflow stays inside result regions. Keyboard scrolling
produced positive offsets and solid focus outlines; pointer scrolling moved the
native point table to188.67px. Current verification-tab warning/error logs were
empty. Full-page fixed-sidebar/skip-link displacement is a capture limitation,
not a confirmed application layout defect. Viewport overrides were reset.

## Remaining scope

Scheduled metric/log collection, raw host/database history, one-year rollups,
additional sources/filter correlation and default SQL Server/Oracle transports
remain implementation work. Native Windows handles/ACLs, least-privilege accounts,
real TLS/network/source credentials and live reads require deployment acceptance.
The entire roadmap still needs its consolidated final verification/handoff.

See [implementation](monitoring-increment.md), [design comparison](monitoring-design-comparison.md)
and [continuation](continuation.md).
