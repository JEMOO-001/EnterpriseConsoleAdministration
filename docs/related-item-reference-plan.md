# Recorded item relationships — prepared next local slice

Prepared by CODEX during the actual Claude limit on2026-10-23. DESIGN ONLY:
no production relationship reader, route, UI or test has been implemented.
The URL-check checkpoint is separately saved/staged and local-green407backend/
318frontend. Continue useful local work without a progression approval gate;
native/mounted execution remains unauthorized.

Primary public evidence checked2026-10-23:
- [Related Items REST](https://developers.arcgis.com/rest/users-groups-and-items/related-items/)
  documents a fixed GET under an item, explicit forward/reverse direction and
  owner/default-administrator access. Current docs use relationshipTypes and
  describe paging. They include Online-specific newer behavior. They do not prove
  every displayed parameter/paging property is supported identically by11.4.
- [Relationship types](https://developers.arcgis.com/rest/users-groups-and-items/relationship-types/)
  distinguishes Map2Service (map to service), Service2Data (derived service to its
  source data) and Service2Service (source service to derived service). These
  have different directions. A recorded relationship is not every configuration
  reference or current runtime dependency.
- [Python API v2.3](https://developers.arcgis.com/python-2-3/api-reference/arcgis.gis.toc.html)
  documents related_items(rel_type, direction) and six longstanding types,
  including those three. Its Python argument name is not evidence of the exact
  underlying REST parameter spelling or11.4 paging wire contract.

Additional primary evidence2026-10-23:
[REST API release notes](https://developers.arcgis.com/rest/users-groups-and-items/whats-new-in-users-groups-and-items/)
place relatedItems pagination under ArcGIS Online February2023. That attribution
does not establish11.4 Enterprise pagination, and it is not proof that Enterprise
lacks it. [REST JS getRelatedItems](https://developers.arcgis.com/arcgis-rest-js/api-reference/arcgis-rest-portal/getRelatedItems/)
uses a relationshipType SDK option, while current REST documentation names
relationshipTypes. An SDK option name alone still does not establish exact11.4
wire serialization. A guessed public source-tag URL returned cache miss/no
source; no environment/installed-package/source inspection or transport occurred.

Next evidence question before the transport is fixed: obtain authoritative11.4
REST wire evidence for single-type selection and paging behavior. Do not guess
singular/plural payload names from an SDK signature or silently send both.
No live endpoint or installed environment/package/source inspection is authorized
to answer it. Public first-party docs/source research is permitted. This question
does not block other local roadmap work. Current REST documentation alone must
not become a claim of11.4 native acceptance.

Chosen proposed useful boundary: selected item owned by the current verified
operator, one of Map2Service/Service2Data/Service2Service and explicit direction,
one explicit page of at most10recorded candidates. Fresh target metadata/ownership
before relatedItems; individual metadata re-read before candidate display.
Default-admin foreign ownership is a later expansion with fresh default-role/
roleId/org authority, not a custom-role-name guess. No native write, index/schema/
retention change, URL fetch, resource/config download or per-target whole-catalog
scan. This is distinct from the private item-ID index and fresh URL text check.

Proposed service/result:
- Cohesive ContentRelationshipsService with injected SharingClient, ContentService,
  verified username/lease and shared traversal gate. Closed relationship enum and
  forward/reverse enum; strict source ID/page. Fixed trusted GET templates; no
  arbitrary path/host/method, includeRecycleBin or caller-supplied native params.
- Total12GET maximum (target, recorded relations,10candidate metadata), cooperative
 20s across shared admission/reads. Native auth rejection cancels the whole result;
  final current/final lease and durable trace checks remain. Shielded writes may
  extend elapsed time. Hidden target yields no relationship read. Changed owner
  yields a known unsupported-scope refusal, never a claim of denied access.
- Per-page positive visible current item projections only; malformed/duplicate/
  self/over-cap IDs never become evidence. Limit title/owner scalars and omit raw
  private item data. Unknown metadata candidates are withheld without hidden counts.
  Relation observation and later metadata reads are not an atomic snapshot.
- Strict version-supported pagination evidence is required for a next page;
  missing/malformed/contradictory counters stay unknown, not complete. Empty list
  never proves unused content, no other relationship types or safe deletion.
  Source/destination meaning must appear in human terms per chosen direction.
- Trace stores one static operation and fixed relatedItems endpoint template with
  validated selected itemID only; no raw native body, usernames, query/body text.
  Existing native body/TLS/redirect/error/credential/session boundaries are reused.

Proposed UI: small lazy item-detail panel, chosen fixed type/direction, explicit
Read relationships/next page only. No auto mount/focus/reconnect/retry, config
reference merging or cache reuse after selection/account/status error. Withdraw
previous evidence immediately during reads/selection changes; ignore late aborted
success401. Local validated item links, accessible existing controls and honest
unknown/withheld/paging limits. Keep main below500kB, no dependency/framework.

Minimal source manifest within approved remaining-work boundary:
backend clients/sharing.py/endpoints.py/observer.py; content/service.py/models.py
and proposed relationships.py/models module; api/content.py/dependencies.py;
auth/connections.py/store.py; operations/catalog.py/traces.py integration only.
New synthetic test_content_relationships.py plus operations_support.py and scoped
content helpers/conftest; NEVER protected test_config.py. scripts/backend.py slice.
Frontend ItemDetailPage.tsx and new lazy panel, dedicated API/projection/controller
plus meaningful Node API/controller tests, existing session/auth/cache seams only
if needed. Applicable AGENTS/Development/Security/DESIGN/spec. Exclude real env/
secrets/runtime/customer/DB/log/browser/session/profile/auth/ignored/outside source.

Acceptance must exercise actual ASGI/session/traces/isolatedSQLite with synthetic
native peers: exact fixed wire/body-freeGET/enum/direction/page; ownership/anonymous/
hidden target, native401/final sign-out; cap/body/deadline/gates; malformed paging,
duplicates/self/malformed IDs, hidden/unreadable candidate, exact source/destination
labels, no misleading empty/unused result. Frontend real request/cancellation/
selection binding and explicit pages. Preserve old assertions, full changed diff
review, focused gates, independent exact Opus5.5 High source review and separate
native/mounted limitations. No prepared plan is delivered product functionality.
