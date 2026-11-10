# Group-sharing administration: source preparation, not implementation

Controller public-source follow-up2026-10-23: [Unshare Item as owner](https://developers.arcgis.com/rest/users-groups-and-items/unshare-item-as-item-owner/)
documents a fixed owner-path POST removing specified group IDs, with itemId and
notUnsharedFrom receipt fields. Candidate supported recovery for the narrow
private-item/one-group add is a NEW explicit remove-that-group preview, fresh
owner/group/conflict checks, one durable intent and reobserved owner sharing.
This is a design inference, not a guaranteed rollback or11.4 native proof. A lost
share response must first be rechecked; it must never trigger another share or
automatic unshare. Concurrent external edits, wider audience flags and
collaboration effects still require explicit conflict handling. Rechecking group
GET documentation again did not establish a complete capabilities/membershipAccess
wire contract; absent fields remain unknown. No native transport was added.

Controller addendum2026-10-22 while reverse-reference author is active: the
documented [User Item (Link)](https://developers.arcgis.com/rest/users-groups-and-items/user-item-link/)
GET at content/users/{userName}/items/{itemID} includes a sharing object containing
access plus group IDs. The page describes access through this link as available
only to the user; do not assume an administrator may read every owner's link
without further evidence. This is a candidate full-group read, not execution proof.
It still reports one access level, not independent everyone/org Boolean flags.
Use the actual link from the owner-share reference; the guessed user-item/ docs
URL was inaccessible. No environment endpoint was contacted.

The owner-share page explicitly changes everyone/org according to its Boolean
parameters and documents confirmItemControl for shared-update groups. Its groups
wording alone does not resolve additive versus replacement or concurrent edits.
Do not infer preservation from HTTP200. A first bounded group-only change may
need to refuse public/org or update/collaboration cases until exact supported
flags/eligibility/semantics are established. This is research, not a dispatched
sharing writer, implemented control, approved live operation or native acceptance.

Controller research2026-10-22 while gateway implementation is active. No sharing
writer has been dispatched and no Portal was contacted. Keep choose-group ->
preview -> explicit apply -> recheck in the remaining queue; it is not delivered
by read-only access investigation or by successful telemetry checks.

Existing code:

- backend/app/access/service.py compares visible item/dependency sharing and
  reported membership evidence. Negative named-user evidence deliberately stays
  unknown; this is not an impersonated request or service-operation access test.
- AccessReport/AccessStep models live in backend/app/content/models.py (there is
  no backend/app/access/models.py). SharingClient is currently GET-only with safe
  bounded JSON/current-session/observer gates, not an authorized mutation client.
- frontend access views already preserve a named subject and show sharing evidence;
  AccessGuidance explicitly records the future governed sharing workflow.

Primary references checked through public documentation only:

- https://enterprise.arcgis.com/en/portal/11.4/use/share-items.htm :11.4 group sharing
  depends on privileges and contribution rules. Shared-update groups also confer
  item editing authority. Feature and map-image items can have coupled service
  exposure, so changing one item is not proof all dependencies work for the user.
- https://developers.arcgis.com/rest/users-groups-and-items/share-item-as-item-owner/ :
  owner-path share is documented for owners/organization admins, with group and
  visibility parameters; success evidence includes itemId and notSharedWith.
  The single access property gives only the highest sharing level, not all flags.
- https://developers.arcgis.com/rest/users-groups-and-items/share-item-as-group-admin/ :
  separate group-administrator operation has different ownership/visibility scope.
  Do not silently interchange it with owner-path sharing for private content.
- https://developers.arcgis.com/rest/users-groups-and-items/share-items/ : batch
  results contain per-item success and notSharedWith, and shared-update consent
  requires explicit confirmItemControl. Whole-batch HTTP200 is not item success.
- https://developers.arcgis.com/rest/users-groups-and-items/privileges/ : owner
  shareToGroup and administrative privileges differ. This is current documentation
  also mentioning newer releases; verify exact11.4 capability before relying on it.

Unresolved before an implementation brief:

1. Exact11.4 read scope for full sharing flags/current group set and owner/group
   eligibility, not just the highest access label or groups visible to an observer.
2. Documented additive versus replacement group semantics of the chosen operation;
   do not accidentally unshare old groups or remove organization/public settings.
3. Shared-update/admin/collaboration groups and dependent map-image/feature services.
   A first bounded add-to-ordinary-group workflow must explicitly refuse unsupported
   update-authority changes rather than hide their consequences.
4. Separate fresh native write authority from the named investigation subject; no
   impersonation or inference of effective user access. User must actually select
   the group/audience and approve exact affected items, without automatic wider share.
5. Reuse governed preview/claim/intent/audit/current-final-authority/unknown-outcome
   patterns from accepted actions without copying unrelated native admin authority
   or their endpoint/client semantics. Unknown POSTs cannot be silently replayed.
6. Recheck the actual sharing read after apply, then rerun named-user prerequisite
   investigation. A matching group does not prove edit/export/query, app-resource
   usability or service permissions. Recovery needs its own authority/conflict preview;
   no guaranteed rollback after concurrent Portal changes.

Prepare a minimal source manifest and have Claude challenge alternatives after the
current writer finishes. Broad remaining-work source authorization permits necessary
project source/synthetic tests/guidance, not secrets/runtime/private/protected data.
All live mutations remain excluded; use synthetic peers and isolated durable audit.
