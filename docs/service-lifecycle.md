# Read current service lifecycle markers

Source is saved and independently reviewed. Frontend148 tests, zero-warning lint,
formatting, TypeScript and build passed. Backend focused52200 passed727 tests/62.22s,
Ruff and26-file formatting. Full backend96031 passed3436 tests,13 environment skips,
one existing TestClient warning/426.11s; Ruff/343-file formatting clear.
That full proof precedes the explicit FeatureServer mapping extension described
below; focused58650 passed767 tests/66.06s/Ruff27-file format and frontend148 tests,
lint/format/types/build passed. Full24712 then passed3476 tests/13 environment skips/
one existing TestClient warning in433.45s, with Ruff/344-file formatting clear.
The earlier full3376/139 proof covers the saved comparison-boundary checkpoint.
Mounted/date-input/keyboard/responsive, PostgreSQL and live11.4 proof remain pending.

In **Performance**, choose an existing backend-configured service probe and use
the separate lifecycle read action. `MapServer` probes use their configured
administrative service directly. A `FeatureServer` probe can use the same named
administrative MapServer only when its existing `CONSOLE_SERVICE_PROBES` entry
explicitly includes `"lifecycle_admin_kind":"MapServer"`. Before and after the
lifecycle read, native MapServer metadata must contain exactly one enabled
FeatureServer extension. These are the administrative MapServer's markers;
individual layer history remains unknown.

An unmapped FeatureServer probe receives a fixed unsupported-kind refusal before
any native request. The Console does not guess administrative types, search for
alternate paths or fall back to another service. Hosted or other service layouts
without that evidenced extension are unsupported by this mapping. Mapping does
not change the ordinary public feature-query path or add query privileges.

This reads administrative lifecycle markers;
it does not run the empty-count query, sample host/database metrics, poll, edit the
service or create a baseline. The selected alias must have an existing
`CONSOLE_SERVICE_PROBES` entry and its Server must match current trusted registration.

The response projects native creation, edit, stop and start markers, optional last
modification time, and the Console read time. Native event order and repeated
markers are preserved. A later last-modified marker does not imply the returned
event list is complete. Native and Console clocks are separate: a future reported
native time is not silently shifted to the Console clock.

This is a current bounded read, not an immutable event journal, physical node
identity, uninterrupted operation proof, effective access test, health verdict or
causal explanation. A permission refusal for lifecycle metadata does not establish
that an ordinary feature query is denied. Lifecycle authority is checked by the
native administrative endpoint; layer Query/Data capability is not required by
this workflow.

The intended protected endpoint is
`GET /api/performance/service-lifecycle?probe=<configured-alias>`. It accepts no
browser-supplied URL, service path or native parameter. The bounded backend read
reconfirms the current configuration, session, exact registration and administrative
service name/type before returning. Drift, permission failures, malformed results
or the overall deadline withhold the result rather than showing earlier facts.
It uses the existing private operation trace without new lifecycle history storage.

Only aliases, typed reported times, fixed event types and interpretation are public.
Native usernames, raw names/paths/addresses, registration IDs, credentials and extra
body fields are omitted. At most128 lifecycle entries are admitted; malformed or
over-limit projections are refused atomically. Event-history coverage and physical
continuity remain `not_established`. Account or service changes and cancellation
hide previous results.

The [Esri REST resource](https://developers.arcgis.com/rest/enterprise-administration/server/serivce-lifecycle-info/)
documents this GET since11.1. The
[Esri Python lifecycle property](https://developers.arcgis.com/python/latest/api-reference/arcgis.layers.toc.html)
explicitly identifies event timestamps as Unix epoch milliseconds. The implementation
uses that documented unit; actual Enterprise11.4 wire responses, endpoint permissions
and UI behavior still need separate real-environment verification.

Forward capture attempts, observed segments and same-segment query-only baselines
are implemented in a separate [manual comparison workflow](observed-query-cohorts.md).
This lifecycle read itself still does not create a baseline. Historical rows are
not backfilled from today's markers or configured aliases. The original
[lifecycle plan](service-lifecycle-plan.md) retains the design rationale.
