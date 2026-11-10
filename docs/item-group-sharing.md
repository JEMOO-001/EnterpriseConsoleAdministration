# Browse an item's reported groups

Opening an item detail page now loads a lazy Group sharing panel for a verified
signed-in Portal session. It lists reported groups in title order, with direct
links to the existing group detail screen. Refresh group sharing explicitly reads
again. There is no polling, automatic failure retry, focus/reconnect refresh or
sharing change. Anonymous sessions receive sign-in guidance instead of this read.

`GET /api/content/{item_id}/sharing` accepts only one validated item ID and no query
parameters. The signed-in trace/session dependency owns the request. The service
first reads current item metadata, then the existing fixed item-groups endpoint:
at most two native GETs. A shared 15-second cooperative budget cancels waits for
a request slot, native exchanges and trace-step writes; shielded trace writes still
drain and the trace is finalized afterwards, so a response can end later than 15
seconds. If metadata is not observed in budget the response is 504
`ITEM_SHARING_TIMEOUT`, recorded as a TIMEOUT rather than a network failure, and no
group request is sent; a budget expiry during the group read leaves groups
unavailable. Other timeouts are not reinterpreted as this budget. Existing
configured HTTP/TLS/body-size/session controls remain; native transport timeouts
and rejected or ended sessions keep their own outcomes. No configuration, member
list, resource, user profile or arbitrary URL is fetched by this endpoint.

The existing group evidence parser joins the documented admin/member/other arrays,
normalizes and deduplicates IDs, validates titles and retains at most 100 groups.
Those arrays classify the calling account, not an investigated user's membership.
The response projects only IDs/titles, highest observed sharing label, evidence
status, cap flag, scope, observation-completion timestamp and fixed limitations.
The item and its groups are separate reads, so this is not an atomic snapshot.
`sharing_complete` and `effective_access_tested` are always false.

A hidden/invalid item yields no group request. Missing, malformed, denied or timed
out group evidence stays unavailable; an observed empty list says only that no
groups were reported to this account. Neither case proves no shared groups or
denied user access. A cap flag means more groups may exist, without an invented
hidden count. Highest sharing does not reveal independent public/organization
flags and is not sufficient for a safe sharing overwrite.

Both sides apply one group-title rule: Unicode scalar values only (a lone
U+D800-U+DFFF surrogate, which ASCII JSON escapes can carry, is malformed; valid
escaped pairs are one code point), at most 1024 code points, and not blank by
Python `str.strip()` (U+FEFF and U+200B are kept, U+001C-U+001F and U+0085 are
blank). One invalid title makes the whole group evidence unavailable in the
backend, here and in access investigations, and the whole report unverifiable in
the browser; it never becomes a response failure or an access denial.

A succeeded trace summary reads "Console operation completed with N tracked
request steps; step counts do not establish dispatch or completion." Steps are
tracked before their requests may be sent, so the count includes pre-dispatch and
unitemized steps. Observed failures are added as observations with a
partial/unknown qualifier, and unitemized steps are reported as not itemized, not
as having run. Each stored step's own status (ok, failed, cancelled or
interrupted) is the only per-request outcome evidence. A succeeded Console
operation with unavailable group evidence does not imply that both native reads
completed.

The frontend validates the exact selected item, status/flag combinations, unique
bounded group IDs/titles, UTC calendar timestamp and bounded fixed-text fields.
Extra raw fields are discarded. Group titles render as isolated React text; only
validated local IDs become links. The query never pauses for browser offline
status (`networkMode: 'always'`), so no paused read resumes on reconnect; retry and
focus/reconnect refresh are off. Groups appear only for a verified signed-in
session with no read in flight and no error, and Refresh is disabled while a read
is in flight. A separate signed-in `item-sharing` query family is aborted and
purged on expiry, account/context changes or anonymous verification even when the
context is unchanged. Public-capable item metadata keeps its existing behavior.

This is a read-only step toward administration. Choosing a target group,
authority/preservation checks, preview, explicit apply, durable audit and recheck
remain unfinished. Reported group visibility alone is not effective access,
membership, query/edit/export permission, full sharing-matrix or deletion-safety
proof. No Portal mutation or real environment connection was executed.

## Local verification and remaining acceptance

Codex ordinary-usage fallback authored this increment while Claude was actually
limited until 2026-10-22 11:10 Africa/Cairo (08:10 UTC). The approved existing
content-browse runner passed 220 backend tests in 29.98 seconds, with Ruff and
17-file formatting clear. Synthetic real-app/session/HTTP tests cover two fixed
GETs, minimal projection, empty/unknown/capped evidence, hidden/unsigned/extra-query
refusal, group-read deadline and sign-out while the response is pending.

Frontend actual-client/parser/QueryClient tests cover minimal projection,
contradictions/calendar/refusal, valid fixed requests, genuine expiry and a pending
read purged during same-context anonymous verification. The existing cache tests
retain all previous assertions and add this family. Final frontend check results
are recorded in item-group-sharing-review.md. These Node tests do not mount the
React panel. Native Enterprise 11.4 representations/permissions, mounted initial
load/refresh/error/group navigation/bidirectional text and independent source
review remain pending. No full-product acceptance is claimed.

Review corrections (Claude, 2026-10-23) add route tests for exact anonymous
refusal, whole-response 401 after a native 401/498 group read, metadata-budget 504
with no group request, durable `content.sharing` traces (two fixed steps, a
cancelled or interrupted group step at the deadline, failed traces when the
session ends), Python/JS title boundaries and the unrelated-timeout path. The
content-browse runner also runs the existing trace and trace-cancellation tests.
New QueryObserver tests use the real query options, API client and online/focus
managers: an offline refresh is sent rather than paused, earlier groups stay
hidden while it is in flight or after it fails, and reconnect, focus and retry
send nothing more. A control shows that the default network mode would pause and
resume on reconnect. These tests still do not mount the panel. Their results are
recorded by the reviewer, not here.

A second correction proves the interrupted group-step case sends exactly one
native GET while storing two steps (the second interrupted) with a summary that
claims no dispatch or completion and a pre-dispatch trace note, and
that Portal-style ASCII JSON carrying high, low, embedded or reversed lone
surrogates is parsed, then refused as unavailable here and in access
investigations; valid escaped astral pairs at the 1024 boundary are kept. Checks
for this correction are pending reviewer execution.

The documented upstream evidence boundary is [Item groups](https://developers.arcgis.com/rest/users-groups-and-items/groups/).
