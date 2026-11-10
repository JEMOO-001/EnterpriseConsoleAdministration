# Recorded logging changes for a performance hour

Status: locally implemented with focused synthetic verification and independent
source review. Mounted UI, PostgreSQL execution and real-environment proof remain pending.

This slice shows the signed-in operator's recorded temporary-logging events for
one completed UTC hour. It uses existing Console audit records and makes no native
request. It adds change context beside response, log and metric evidence without
claiming a native change caused a slowdown.

## Evidence contract

- Select exactly one aligned, aware UTC hour within the previous 90 days.
- Return at most 200 owner-private events, oldest first, plus an explicit truncation
  flag when more matching records exist. The hour includes its beginning and excludes
  its ending. Ownership is exact canonical Portal and case-sensitive account.
- Project only opaque event/action IDs, recorded source alias, fixed event-stage code
  and event timestamp. Do not expose settings, paths, session references, source
  fingerprints, executor identities, raw messages or credentials.
- Distinguish reservations, dispatch intent, reported/refused/unknown outcomes and
  observed native evidence. A reported request is not a proven settings change;
  an unknown attempt does not become settled from this history view.
- Aliases are displayed as recorded. Current physical-target association is not
  established; a reused alias cannot establish that an old event belongs to the
  currently selected service or Server. This is not a complete native change log
  and excludes other operators' private records and changes made outside Console.
- Reconfirm session and clock around awaited storage work; a saved read makes no
  native call, creates no write authority and changes no action/recovery state.

## Use and verification

The protected read is `GET /api/monitoring/history/logging-changes?hour_start=...`.
Supply one completed UTC hour, for example `2026-10-16T09:00:00Z` when it is within
retention and complete. The operator identity comes from the verified session.
The Performance comparison panel shares its selected hour with a manual recorded
logging-history read. It does not poll. Saved-action links open read-only status;
they do not reconstruct preview/apply consent.

Focused backend check `python scripts/backend.py check --slice logging-changes`
passed 141 tests in 22.72 seconds, with Ruff and six-file formatting clear. This
includes the safe refusal when the 90-day cutoff passes between route admission
and storage admission. Frontend passed all 106 tests, lint, formatting, TypeScript
and production build. Independent local storage/API review found that cutoff error;
it was corrected and covered by a deterministic regression. Root reviewed the
frontend projection, cancellation, cache purge and neutral event labels.

The subsequent full backend check passed 3274 tests, with 13 environment skips,
one existing TestClient warning and Ruff/329-file formatting clear in 400.62 seconds.
Review also found that reopening a saved event substituted the current source when
its recorded alias was retired. The correction preserves the recorded alias for
saved GET reads, even with an empty current catalog, while blocking preview/apply/
native recheck for that retired selection. Invalid or duplicate URL selections do
not fall back to a different source. Six regression tests bring the verified frontend
total to 112, with lint, formatting, TypeScript and production build clear.

The eventual consolidated product verification remains owed. Browser/live
proof remains subject to the existing restrictions. The human approved the exact
16-file Claude review on2026-10-16. Read-only Sonnet5.5/xhigh was confirmed in CLI
metadata, but both bounded review/closing attempts timed out without a report. No
Claude verdict is claimed. Independent local reviews and gates are recorded above. Association dependency
files and the separate retired-source workflow files are outside that transfer scope.
