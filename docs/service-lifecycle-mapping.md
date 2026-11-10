# Explicit lifecycle mapping for a feature-service extension

The mapping source and synthetic tests are saved and independently reviewed.
Focused58650 passed767 tests/66.06s, Ruff/27-file format; frontend148 tests, lint,
formatting, TypeScript and production build passed. Full24712 passed3476 tests,
13 environment skips and one existing TestClient warning in433.45s; Ruff and
344-file formatting passed. No live configuration or
service was changed. Mounted, native11.4 and deployment checks remain pending.

For an existing configured FeatureServer probe backed by the same named
administrative MapServer, add this field to its `CONSOLE_SERVICE_PROBES` object:

```json
"lifecycle_admin_kind": "MapServer"
```

This is an explicit backend declaration. The public source, folder, name, layer
and fixed empty-count query remain unchanged. MapServer probes retain their
existing default. No browser parameter can supply a mapping or destination.
Without the declaration, a FeatureServer lifecycle read is refused before native
contact. No fallback or automatic administrative-type inference is implemented.

The MapServer's administrative metadata must match the configured leaf name and
type and expose exactly one enabled FeatureServer extension, both before and
after the lifecycle read. The extension list is bounded to64 entries; malformed,
missing, disabled or duplicate feature extensions withhold the whole result.
Only Boolean `true` or the exact string `"true"` establishes enablement. Current
configuration changes, final registration drift, session revocation and the
existing deadline still withhold evidence. There is no Query/Data capability gate
and no feature query is sent by this lifecycle action.

The returned events belong to the administrative MapServer. They do not establish
individual feature-layer history, effective feature access, physical continuity,
complete coverage or a cause. Other hosted-service layouts without this observed
extension remain unsupported. This extension adds no schema, history collector,
cohort, public DTO fields or native mutation.

The [Enterprise11.4 Windows guidance](https://enterprise.arcgis.com/en/server/11.4/publish-services/windows/feature-services-and-client-applications.htm)
shows the feature extension and string enablement representation for federated or
stand-alone services. The [Server service definition reference](https://developers.arcgis.com/rest/enterprise-administration/server/createservice/)
documents Boolean enablement. These references guide read validation; the Console
does not execute the edit/create instructions in those pages.
