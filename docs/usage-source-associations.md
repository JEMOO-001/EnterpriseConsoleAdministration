# Current configured sources for a usage resource

Status: locally implemented with full backend regression, frontend checks and
independent source review. Mounted and real-environment acceptance remain pending.

The Console can be configured with an exact relation between a native usage-report
resource and host/database metric aliases. This is an operator-declared relation.
It is not an automatically discovered dependency, a verified physical identity or
evidence of which sources served a historical hour.

## Configuration

The backend-only `CONSOLE_USAGE_RESOURCE_ASSOCIATIONS` is a JSON list, empty by default.
Configure up to 64 unique Server/resource relations and up to 16 unique destinations
per relation. Every Server alias and metric alias must already exist in its own
configuration. Use the exact native `resourceURI` from the report definition, for
example:

```json
[
  {
    "server_source": "hosting",
    "resource_uri": "services/Public/Roads.FeatureServer",
    "metrics": [
      {"kind": "host", "source": "arcgis-host"},
      {"kind": "database", "source": "enterprise-db"}
    ]
  }
]
```

This example is synthetic. The raw native URI stays on the backend. The mapping
does not authorize a reader: each destination still requires its separate exact
Portal/account read grant and current runtime catalog authorization. Source names,
shared hostnames, logs and similar-looking references never create a relation.
Apply configuration changes through a controlled application restart/runtime
replacement. This feature does not provide a hot-reload or administration endpoint.

## Read and interaction contract

`GET /api/monitoring/history/associations` accepts only one each of `source`,
`report_ref` and `resource_ref`. The protected, traced read verifies the current
registered Server and native average-response series, resolves the exact configured
relation, filters current destination grants, then rechecks native visibility,
registration, configuration and session before returning. A bounded overall deadline
withholds a result that cannot be confirmed. It samples no host/database and reads
no saved captures.

Only permitted kind/alias pairs are returned. Hidden aliases, hidden counts, raw
resource URIs, endpoint addresses, credentials and identity fingerprints are omitted.
An empty list means no relation is both configured and currently permitted; it is
not evidence that the resource has no dependencies.

The comparison's metric-capture section offers an explicit current-relations read.
Choosing a listed source fills the existing capture selector. A separate click is
still required to read saved captures; no new native metric sample is taken. Manual
selection of another granted source remains available with its association unknown.
Current configuration never establishes historical continuity, health or cause.

## Verification and remaining proof

Focused backend6254 passed153 tests in26.77 seconds, with Ruff/eight-file formatting
clear. The frontend passed121 tests, lint, formatting, TypeScript and production
build. Root and independent backend source review checked current native visibility,
exact current Settings endpoints against the registration witness, source timestamps,
grant filtering, postwait drift refusal, private output and copied configuration.
No storage migration, native metric read or live mutation was performed.

Full backend12468 passed3326 tests in415.93 seconds, with13 environment skips,
one existing TestClient warning and Ruff/335-file formatting clear. Independent
frontend review found no additional material issue. These proofs precede the
separate test-only fixture opt-in/composition extension.
Browser/mounted/responsive behavior and real ArcGIS 11.4 configuration
remain pending under existing restrictions. This slice does not complete lifecycle
baselines, unified investigations or the wider Console roadmap.

## Synthetic local example

Set `CONSOLE_FIXTURE_USAGE_ASSOCIATIONS=true` before starting the existing isolated
fixture; only exact lowercase `true` enables two fixed synthetic relations and the
existing comparison seed. The owner sees its existing host/database aliases; the
reader gets a neutral empty list. All fixture Settings boundaries override inherited
real mappings and the API receives actual lifespan runtime Settings.
`CONSOLE_FIXTURE_METRIC_HISTORY=true` independently seeds saved captures, preserving
existing matching hours. Relation configuration alone never samples or seeds metrics.
See [development setup](../RUN-DEV.md). Focused32044:175tests/35.74s/Ruff12fileformat
and independent fixture review passed; full3326 predates this test-only extension.
No browser/server was launched for verification.
