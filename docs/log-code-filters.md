# Planned manual native log-code filters

Status: next bounded step 6 acceptance contract; not implemented or verified.
The wider monitoring/diagnosis and administration roadmap remains unfinished.

The manual Logs Center read will accept an optional `codes` selection. Reuse the
existing signed-in `/api/logs` query, source trust, safe native reader/projection,
private retention and request traces. No new destination, credential, raw logging,
schedule or polling workflow is admitted.

## Source-specific inputs

Use at most 256 characters and 16 comma-separated terms. Terms contain positive
ASCII integer codes 1–999999 or inclusive `start-end` ranges. Normalize harmless
spaces/leading zeroes into a canonical selection. Refuse malformed, negative,
reversed and oversized selections and repeated query fields with fixed safe
errors before any remote/native or private-history read.

Portal accepts exact codes and ranges. Server accepts exact codes only; its range
support has not been established. Console/IIS reject every nonempty code selector
before local grants, credential lookup, storage scans or agent contact. Codes are
native source-specific values; matching numbers do not join different source types.

Esri's [Portal 11.4 log guidance](https://enterprise.arcgis.com/en/portal/11.4/administer/windows/work-with-portal-logs.htm)
documents exact codes and ranges. Its [Portal query API](https://developers.arcgis.com/rest/enterprise-administration/portal/query-logs/)
shows `filter.codes`, while the [Server query API](https://developers.arcgis.com/rest/enterprise-administration/server/logsquery/)
establishes exact integer arrays. Both current REST pages identify negative
exclusions as 12.0 behavior; those are excluded from this 11.4 contract.

## Evidence and compatibility

Send Portal bounded string terms/ranges and Server integer arrays in native
`filter.codes`; never expand a range. Then independently
enforce the selection against strict returned integer codes. Omit missing,
malformed or contradictory codes from filtered events and pattern groups, retain
actual scanned counts and mark coverage incomplete even when native `hasMore` is
false. Group only retained matching events. Preserve existing
severity, paging, multiplicity, response limits and the three-page/600-row budget.
Observed matching records are not complete totals or established causes.

Place the selector on manual `LogQuery`, preserving `TailSelection`/fixed collector
plans and logs-for-hour behavior. Tail code-selection attempts are rejected.
Add a default-empty canonical `applied_codes` to `LogInspection`; revalidate its
bounded syntax on retained decode. Existing saved JSON remains readable and
newly filtered retained warnings identify their selection. Never infer absent
metadata from kept event codes. No schema or dependency change is expected.

Show a source-specific Log codes input and concise examples in Additional filters,
with an explicit clear action. Results label the applied selection, including
saved evidence. Reuse existing controlled source keys, account cache purge, typed
API requests and plain-text components. The manual cache key includes the code
selection; account/source changes cannot relabel previous evidence as a new read.
No effective access or raw log claim.

The manual `/api/logs` handler rejects repeated singleton source/time/filter query
fields before source access, without changing unrelated routes. Console/IIS refusal
precedes local source grants/catalog/configuration lookup; direct reader validation
also rejects unsupported code fields.

Required proof: actual native parameters and strict local enforcement, unsupported
source/range refusal before reads, repeated/invalid inputs, legacy saved payloads,
complete/partial/empty coverage and groups, exact owner/session privacy, expiry,
cancelled storage cleanup and preserved tail/collector/hour-context behavior.
All peers remain synthetic; focused gates and independent review precede the next
checkpoint. Mounted UI and live 11.4 compatibility remain separate pending proof.
