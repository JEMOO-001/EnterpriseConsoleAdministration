# Temporary detailed logging: next acceptance contract

Status: researched implementation contract; not implemented or verified. This is
the next monitoring slice under specification8.3. Existing current-settings reads
are implemented separately; no detailed-logging button should promise restoration
until the following native and durable workflow is complete.

## Native operations and limits

Esri documents an authenticated POST to `logs/settings/edit` for
[Portal](https://developers.arcgis.com/rest/enterprise-administration/portal/edit-log-settings/)
and [Server](https://developers.arcgis.com/rest/enterprise-administration/server/editlogsettings/).
The Server edit affects the site. Tokens belong in the POST body, and endpoint
permission must be checked against the actual target. Current privilege descriptions
are not a live ArcGIS11.4 compatibility proof.

The first workflow should change only the native level to FINE for a fixed15 minutes,
then restore the captured previous level. Directory, retention and Server error-report
settings must be preserved. Do not assume omitted edit parameters preserve values;
prove the selected native request shape through synthetic transport tests and retain
an explicit real11.4 verification requirement. There is no browser-owned native URL,
arbitrary body, duration, directory or credential.

## Required behavior before shipping

1. Exact backend Console grants are separate from a Portal role recorded at sign-in.
   Start disabled and read-only by default. Preview and apply require a current
   verified actor, explicit allowed source/action, original session/CSRF/origin checks
   and actual native authority. Do not infer write permission from a settings read.
2. Preview captures the source identity, previous safe settings, proposed FINE level,
   site-wide impact and restoration requirement. Missing/invalid settings or missing
   restoration setup must refuse apply. Private paths/raw credentials stay outside
   responses, traces and browser caches.
3. Persist the private snapshot, actor, action, source witness, deadline, audit record
   and restoration obligation before any native POST. One source cannot have two
   overlapping windows. A single-use, short-lived preview must refuse drift, replay,
   another actor, changed session/source/grants and unavailable storage.
4. Use a fixed native write transport with no blind retry. Ambiguous response,
   timeout, cancellation or process death after dispatch must leave a durable
   reconciliation/restoration obligation rather than claim the update failed safely.
   Confirm the applied level with a new fixed read and distinguish sent/confirmed.
5. Restoration must survive process restart and must not rely on the original browser
   session. Use separately configured backend restoration authority, never a saved
   browser token. Recheck source identity and current settings. Preserve external
   changes; mark a conflict for recovery rather than overwrite a different level or
   unchanged settings that no longer match the snapshot.
6. A late/restarted worker attempts due obligations with durable claim/lease/progress,
   bounded retries and audit outcomes. Console downtime can delay restoration until
   it runs again; the UI must expose overdue/conflicted/failed states accurately.
   Turning on read-only mode prevents new changes while preserving explicitly
   authorized recovery obligations under their documented policy.
7. Recheck exposes captured source/time, previous/applied/current level, restoration
   deadline and actual evidence. Keep the UI small: choose source, preview, explicit
   apply, status/recheck and recovery. No success toast should imply native proof.

## Proof and continuation

Cover fixed POST shape/token placement, parameter preservation, fresh authority,
identity drift, unsafe native responses, CSRF, actor isolation, replay/overlap,
storage refusal, cancel/deadline phases, ambiguous dispatch, restart recovery,
external-change conflict and actual restore/recheck through synthetic native peers
and real durable storage. Review production, tests and UI independently; update
status/security/design and save a clean checkpoint only after the slice passes.

No live apply/restoration or deployment is authorized unattended. Missing real
credentials and setup do not justify skipping local implementation, and this
contract does not complete the product or authorize an external source transfer.
