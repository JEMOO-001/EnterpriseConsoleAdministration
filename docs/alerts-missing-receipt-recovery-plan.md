# Missing alert receipt — implementation checkpoint and original design

CURRENT2026-10-24 05:47UTC: CODEX implemented bounded explicit local dismissal;
see alerts-unknown-dismissal.md for exact behavior, manifest,145backend/
347frontend proof and cancellation counterexample. Earlier design below is
historical. No404 auto-unlock/noncommit inference; missing/malformed/outage
evidence stays locked until valid bound read/acknowledgement, then the old
outcome remains explicitly unknown. Eight local references, new preview/
consent, no backend production change. Independent SAME782 combined closure
after ACTUAL09:10UTC and mounted/native/consolidated acceptance remain pending.

## Original candidate design (historical, implemented boundary qualified above)

CODEX prepared after the local-green reply/state binding during ACTUAL Claude limit
until2026-10-24 09:10UTC. No implementation, proof or acceptance of this flow.
The existing UI still needs page reopen when receipt is missing/nonterminal and
the earlier apply remains unknown. Do not treat this plan as a progression gate.

Required distinction: an unavailable404, an unused or expired receipt, or a status
read showing no matching event does NOT prove the earlier evaluation never
committed or can never commit. Keep uncertain locked by default, no automatic
POST/retry, no inferred failed/applied outcome, no restored consent. A matching
terminal receipt remains the direct resolution path. Tight reply matching must
stay intact.

Candidate useful behavior: explicit local dismissal of an unknown preview after
a fresh successful owned status AND history read for that exact preview/account,
followed by a new literal acknowledgement that the earlier result remains unknown.
This changes only local presentation; never delete or rewrite server history,
mark a health alert recovered, or call an evaluation failed. Keep a clear unknown
reference/banner when closing the preview, then require a genuinely NEW server
preview and fresh consent before any later evaluation. A download/read response
or an identical policy/anchor event is not proof of this ticket's commit.

Before implementation challenge the exact state model: use one bound recovery
record (ticket/probe/revision/anchor/reason/read-witness), not independent loose
booleans. Reset acknowledgement on ticket/account/status-read replacement and
dispose; refuse dismissal on malformed/failed/late/cross-context reads or without
literaltrue. Ordinary discard must remain blocked while uncertain. Only the new
explicit acknowledged local action can close its view, with old outcome still
unknown, never automatic404 unlock. New preview creation must re-read current
backend revision/authority; prove old in-flight apply versus new preview/apply
cannot produce duplicate events/inbox through current atomic admission/revision/
ticket fences. Do not assume status is a serial barrier before reading the actual
backend store/service/transaction source. If existing fences cannot prove this,
fix the responsible authority boundary rather than bypass it in the browser.

Concrete minimal candidate manifest: frontend features/alerts/alerts-controller.ts,
AlertPreview.tsx and a small recovery component/AlertsPage.tsx only if actual
presentation ownership needs it; existing api/alerts.ts/session-read.ts/auth
context, tests/alerts.test.ts, DESIGN/current classes and this feature record.
READ backend alerts/service.py/store.py/models.py, auth/session and database/
shielded/admission seams for actual in-flight authority; necessary synthetic
test_saved_health_alerts.py/operations_support.py/conftest and fixed alerts runner.
Backend edits only if a demonstrated missing fence requires them, with explicit
minimal design and synthetic proof first. No new native/external call, browser/
server/fixture launch, storage cleanup, credentials, export/transfer or artifact
recovery. Never protected test_config.py SOURCE or real env/secrets/runtime/
customer/DB/log/browser/session/profile/auth data, ignored/outside/unrelated source.

Proof needed: real API404 versus503/401/network, no automatic clearing/replay,
nonterminal receipt stays unknown, exact ticket/read/account binding, failed read
withholds acknowledgement, doubleclick and literal confirmation, disposal/late
events, current new preview/consent only, actual synthetic delayed apply/final
authority versus re-preview and one audit/inbox. Node does not mount React; focus/
checkbox/live announcements/keyboard remain mounted acceptance. Capacity/archive,
maintenance/incidents/fullDTO and broader roadmap remain separate unfinished work.
