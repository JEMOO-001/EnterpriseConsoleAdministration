# Private operator incidents — implementation and design history

CURRENT2026-10-24 15:25UTC — CODEX DIRECT, NO CLAUDE: private operator incidents
implemented/local-green. Choose owned saved openings (including archived), title,
immutable plain notes/timeline and operator resolution through exact preview/
literal confirmation/apply/recheck/receipt or durable record. Underlying health
alerts/inbox/evidence remain unchanged; grouping is not inferred cause or health.
100incidents-owner/1000global/10members/100ordinary timeline+one reserved close;
<=243000 combined ticket duties.0017 preserves earlier state and preflights older
downgrade duties before DDL. Verified historical evidence survives an unreadable
current head; current state stays unknown.
FINAL195backend/104.58s/Ruff28 and372frontend/1866.4037ms plus lint/format/types/
build; main497.04kB/lazyAlerts60.07kB/reverse28.12kB/no warning. Node does not mount
React. Only four old schema-head expectations0016->0017 changed; all other old
assertions retained. See private-incidents.md for exact manifest/failures/limits.
No independent/native/mounted/consolidated/product/deployment acceptance.
Full ordinary-alert DTO/durable unknown reconciliation/more rules/dependency-aware
dedup/scheduling/synthetic adapters/N7/N8 and broader6–13 remain. Old entries below
are historical where superseded; no Claude dispatch or denied command retry.

The actual bounded create/note/operator-resolution workflow is now recorded in
private-incidents.md. Immutable membership/title, notes<=1000 and reserved close
are implemented; broader automatic correlation and incident change workflows
remain unfinished. The planning text below is historical where superseded.

## Historical preimplementation design (superseded above)

CODEX direct, NO CLAUDE. This document adds no incident code/schema/API/UI/proof.
Current saved-health policies/archive/maintenance are bounded local workflows;
incident grouping is a separate remaining step9 capability. No progression gate.

Concrete implementation choice2026-10-24: first create/note/resolve workflow,
immutable membership, no reopen/retitle/delete. Notes use1000 Unicode characters
instead of the proposed2000, fitting the existing8KiB body cap with ten members.
Each creation counts as timeline entry1; ordinary notes stop at100 and a reserved
101st event can operator-resolve an open incident. Unknown member/source reads
stay explicit; later operator resolution does not require inventing healthy or
verified evidence. Exact member/source/head snapshots are privately witnessed.
Implement via cohesive app/incidents package, api/incidents.py,0017 and a lazy
Alerts-page child; AlertService provides only composition using the existing
database/clock/private ticket repository. No native/API transport is added.

First candidate: explicit operator grouping of up to10 owned durable alert-opening
IDs, a short plain-text title, operator notes and an incident timeline. These
relationships are OPERATOR assertions, not inferred shared cause or confirmed
native dependency. A manually resolved incident does not recover or close the
underlying health alerts; show those states separately. Saved open/recovered
alert evidence remains unchanged, including when its evaluation is archived.
Only the operator's fixed Portal/account may select/read members; no arbitrary
item/job/customer subject or raw native payload is accepted.

Create/note/resolve each require an exact preview, literal confirmation, current
incident revision and current/final authority under shared admission. Re-read
owned opening evidence on apply; no IDs from missing/inaccessible evidence may be
treated as verified members. Concurrent changes admit one revision; immutable
timeline/audit plus exact receipt and durable record support lost replies. No
automatic POST replay/404 noncommit inference or restored consent. Notes are
bounded plain text with control-character policy and React escaping, never HTML.

Proposed bounds to challenge against actual source:100 incidents per owner,
1000global,10members,120-character title,2000-character note,100 ordinary timeline
entries plus one reserved operator-resolution event for an existing open incident.
No reopening/auto grouping/automatic pruning/reset or notification in the first
slice. Preserve a close duty at capacity; calculate shared receipt/storage bounds
before implementing. A closed incident is a local operator workflow result, not
a claim that Enterprise is healthy. Design bounded list/detail paging and
explicit page-held recovery before writing the UI.

Concrete candidate EDIT manifest: new cohesive backend/app/incidents models/
repository/service, small app/api/incidents.py, storage/schema.py plus exact
0017 successor to0016, operations/runtime.py/main.py only composition/router,
scripts/backend.py fixed isolated slice/manifest; new synthetic incident tests
and existing alert/archive/maintenance preservation fixtures as needed. READ only
current alert event ownership/history, admission/transaction/auth/CSRF/session
and synthetic helpers within the approved project scope. Frontend dedicated
typed API/projection, small incident list/detail/preview/timeline components and
controller, bounded account lifecycle, existing Alerts route or explicit small
lazy route only if it makes the workflow clearer, synthetic tests and DESIGN/docs.

Prove with actual migrated tempSQLite/ASGI and synthetic peers: exact owned
members including archived openings, no cause/health override, caps/reserved
resolution, immutable audit and earlier state preservation, strict scalar/body/
CSRF/current-final authority, stale/racing applies, cancellation drain and exact
receipt/record after cleanup/new session. Node tests do not mount React. No real
env/secrets/runtime/customer/database/log/browser/session/profile/auth data,
protected test_config.py SOURCE, ignored/outside/unrelated source, artifact
recovery, external/nested transfer, browser/server/fixture launch or live/native
mutation/send. Prior denials remain; no new model/provider/account/billing change.
