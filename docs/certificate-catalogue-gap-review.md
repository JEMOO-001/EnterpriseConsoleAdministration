# Next certificate catalogue gap — controller review, 2026-10-22

Prepared only while the separate gateway implementation owns its files. Do not
dispatch another writer until the current gateway source/report is frozen and
accepted/saved. Existing catalogue behavior must not be mistaken for missing whole
certificate inventory: Portal/Server alias discovery and bounded metadata reads
already exist in backend/app/inventory/certificates.py.

Specific remaining source findings:

- Date policy currently uses end<=now+30days (inclusive), no7day tier. The full spec
  requires <30day warning/<7day critical. Gateway's new bounded policy deliberately
  does not silently change this adjacent category.
- With metadata present but missing/invalid/reversed dates, the code changes only
  detail_observation.message; it can retain healthy from a successful HTTP metadata
  read. An administrative read succeeded, but certificate validity is unknown.
- Expired/not-yet-valid catalogue dates currently mark Down. These are metadata
  validity facts, not proof a gateway or application is down. Concrete invalid or
  near-expiry metadata should remain separate from health of a live connection.
- Detail metadata failure does not currently make catalogue.complete false; verify
  whether that field promises enumerated aliases only or inspected details before
  changing it. Do not conflate coverage, trust and validity.
- Metadata uses epoch milliseconds via existing projection.epoch; NaN/infinity,
  booleans, bounds and exact boundary rounding need focused proof if changed. Do
  not introduce a timestamp-unit heuristic or change all callers without evidence.
- checked_at currently describes the admin request, while validity comparison uses
  a later now(). Define/store the observation-time policy once and never recalculate
  against current time on saved reads.

Existing positive integration test in tests/test_inventory.py uses45day metadata,
expects two healthy catalogue rows and safe persistence/privacy/trace bounds.
Preserve it; add actual CertificateInventory/CollectionRun synthetic-peer cases for
thresholds, bad metadata and failed details rather than duplicate a fake policy.
Existing tests/test_inventory_retention.py covers exact actor/Portal retention and
save-time revocation. Native provider/real11.4 metadata and mounted UI stay pending.

Next task should compare a tiny shared inventory-only expiry policy against reuse
without extraction after the gateway implementation actually settles. Two real
consumers may justify sharing, but do not invent general certificate management,
chain trust, revocation/import/rotation/all-cert coverage or new dependencies.
Minimal likely manifest: certificates.py, settled gateway expiry helper if any,
models/projection/run/snapshots as read-only context, relevant inventory tests,
scripts/backend.py bounded slice, inventory UI helper if the policy needs visible
critical-vs-warning text, feature docs. Prepare exact task brief before delegation;
the broad approved source boundary covers task-necessary project code/synthetic
tests/guidance, not secrets/runtime/protected/native execution.
