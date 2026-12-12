# Read-only group-sharing impact inspection

CURRENT 2026-10-26 08:42 UTC — local backend implementation only. This is a
read-only inspection route, not a governed sharing action.

`GET /api/content/{item_id}/sharing-impact?group_id=…&username=…` requires the
existing signed-in read boundary and accepts exactly one group ID and one
investigation username. It observes the owner’s exact private candidate of a
governed-sharing type (Web Map, Web Mapping Application, Feature Service, Map
Service, Image Service, Vector Tile Service since the 2026-11-16 layer-sharing
extension) and one ordinary same-organization contribution group with the strict
repeated native evidence reader. In parallel, it reads the
bounded dependency graph and only the selected username’s reported membership
list. The complete inspection has a 25-second outer deadline; the underlying
candidate observation retains its stricter 15-second freshness window.

Before returning, the service requires the second root observation to match the
candidate’s ID, exact owner, title, type, modification time, and private sharing
state. A mismatch or expired candidate withholds the whole response. Dependencies
are limited to the existing 25-node, 80-edge, depth-three, 20-second inspection.
Malformed item/group/user selections are rejected before any upstream read.
External URLs are not contacted or returned. The response keeps the root’s
observed private state, reports a named user’s membership only as Portal-reported
evidence, and marks dependency sharing as observations rather than access
predictions. Conflicting, missing, or unavailable membership evidence remains
unavailable; an absent membership is explicitly not proof of denied access.

The operation changes no Portal state. It does not consume a Console grant,
persist a preview, grant or revoke sharing, test effective item/service access,
alter dependencies, or provide durable action recovery. The configured sharing
permissions remain disabled and are not wired to this inspection. No UI has been
added. The future writer still needs a bounded preview/claim/intent store,
per-item exclusion, one fixed owner POST, audit, receipt-versus-observation
separation, explicit recheck, and supported unshare recovery. Native 11.4 field
compatibility is still unaccepted.

Scoped synthetic verification: the fixed `group-sharing-impact` backend runner
passed **275 tests in 52.45 seconds**, including existing sharing-authority,
dependency-sharing, access, content-sharing, session, trace, and cancellation
regressions. New tests cover the read-only ASGI route, reported/not-reported/
conflicting memberships, invalid group rejection before sibling reads,
external-address omission, root-state conflicts, and the fixed
`sharing_applied=false` and `effective_access_tested=false` response facts. The
route test overrides signed-in services and does not replace full
session/mounted acceptance. Formatting and Ruff passed. This is CODEX self-review,
not independent acceptance; mounted UI, native Portal, optional PostgreSQL,
consolidated regression, and full-product acceptance remain pending.
