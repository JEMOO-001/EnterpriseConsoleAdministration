# Temporary detailed logging: next acceptance contract

Status: internal authority, settings-preservation foundation and admitted private
baseline read implemented and verified locally; the governed workflow below remains unfinished. This is the next
monitoring slice under specification8.3. No mutation endpoint, button, worker or
automatic restoration is enabled by this foundation.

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
   and restoration obligation before any native POST. One physical native target
   cannot have two overlapping windows, including different configured aliases or
   operators addressing the same native admin base. Lock by canonical Portal,
   target kind and native admin base; separately retain and recheck organization
   and registration witnesses. A single-use, short-lived preview must refuse drift, replay,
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

## Implemented foundation and proof — 2026-10-10

`CONSOLE_LOG_DEBUG_ENABLED` defaults false and grants default empty. Exact grants
bind canonical configured Portal, case-sensitive verified username and Portal or
configured Server alias; duplicates, unknown sources and another tenant are
refused. This Console permission is independent of native authority and must be
constructed from current configuration for each admission. A flag or grant does
not expose any native write capability.

Private `LogDebugBaseline` validates complete native level, absolute Windows log
directory, integer retention and Server error-report count; OFF and zero remain
explicit. Its serialized recovery snapshot contains a directory digest, never the
path. Comparisons detect source, level and preserved-setting drift. Internal native
fields explicitly preserve supported settings when changing only a recognized
level. These pure models perform no network or filesystem access and confer no
session, source-identity or native authorization.

Foundation checkpoint `5f9e948`: full backend **2580 passed,13 environment skips,one existing TestClient warning
/307.13s**, Ruff/273-file formatting clear. The focused authority/baseline gate
passed132 tests /21.02s before a final defensive count guard; the full gate covers
the final source. Independent local production/test review is clear. No frontend,
dependency, schema, real environment configuration or native system changed.

## Admitted private baseline read — 2026-10-10

The internal `NativeLogSettingsService.read_baseline` now captures complete private
settings through the existing fixed native read transport. It checks original
session, shared admission, current configured source, Portal organization and
unique Server registration before returning. Final identity revalidation, timeout,
cancellation, ended session or configuration drift withholds the private capture.
Unavailable or incomplete native settings refuse a baseline with fixed safe text;
a successful read still supplies no native write authority.

The capture is request-local, including concurrent calls to the same service. Its
safe source snapshot hashes identity facts and the physical native admin base.
Aliases sharing that base produce the same physical key; organization/registration/
public-base drift changes the separate identity digest. Hashes implement no durable
lock themselves. Raw paths and witnesses stay outside the existing public response;
public current-settings reads retain their previous missing/invalid evidence behavior.

All backend tests: **2619 passed,13 environment skips,one existing TestClient warning
/308.46s**; Ruff/formatting clear on eight files covering the changed native source
and tests. Independent local production/test review is clear. The initial inspection
runner selected the full test suite; its bounded pattern mapping is now explicit
and CLI parsing passed. Frontend remains unchanged and previously verified. No
write endpoint, schema/dependency change, live native contact or new external source
transfer was added.

Next: durable single-use preview,
physical-target overlap lock, action/audit/restoration obligation and restart-safe
worker; separately configured restoration identity; preview/apply/recheck API/UI.
The seven requirements above remain acceptance conditions, not completed features.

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
