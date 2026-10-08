# Retained usage history acceptance

Extend the existing Evidence Workspace with a Monitoring tab for private service
history. Preserve DESIGN.md tokens, navigation, keyboard table regions and small
components. This is an extension of the established administration interface.

The operator selects a configured Server, existing native report and currently
visible resource/metric. Each history request verifies that identity through a
fresh unfiltered native report read, then displays private retained evidence.
Selections never accept arbitrary URLs, credentials or SQL.

- Five-minute and hourly UTC buckets retain up to 365 days, subject to explicit
  storage bounds. Raw native slices retain 14 days.
- Repeated captures replace canonical observations. Overlapping native intervals
  are excluded; unknown first widths and coarse intervals remain incomplete.
- A partial sum or maximum describes accepted observations. Unknown remains
  distinct from zero, and weighted averages require matching native counts.
- Window controls remain within 4096 buckets; operators can browse older windows
  using a UTC ending. Fifty rows per page keep retained history readable.
- Loading, failed source verification, no current series, no retained evidence,
  retention/cap limits and complete versus incomplete coverage are distinct.
- Sign-out/expiry/account change purges history and collector queries with the
  existing session cache. No prior-account history appears during transitions.

Root browser review target: configured synthetic series, zero versus unknown,
partial coverage reasons, historical window, table keyboard scrolling/pagination,
desktop and 390px layout. One first batched visual check, at most one bounded
material-correction batch; independent review resolves remaining findings.
No native/live or whole-product completion claim follows from fixture proof.

## Recorded result — 2026-10-09

Actual synthetic browser checks covered complete/partial/unknown UTC buckets,
weighted averages, six-page navigation, contained mobile overflow, a two-source
metric collection job and paused schedule, and saved exact-int64/zero database
and Windows/IIS evidence. The new history table region is focusable; the immediate
ArrowRight measurement did not establish horizontal keyboard movement. This
remains a verification limit, not a claimed pass. A fresh independent review
cleared the source and desktop/mobile captures in
`.impeccable/review/monitoring-history-metrics`.

The final history correction passed 71 focused tests and an independent 71-case
rerun. The combined backend gate passed 1,294 tests with 13 environment skips and
one existing TestClient warning; frontend 19 tests, lint/format, types and build
passed. See [history semantics and full bounds](usage-history.md). Whole-roadmap
final verification remains separate.
