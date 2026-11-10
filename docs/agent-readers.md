# Standalone Windows and IIS reader foundation

This package supplies local, read-only evidence for a separately hosted agent. The
protected Console transport below reads only explicitly configured and granted
agent aliases. No agent is deployed or registered as a service, and this is not a
complete monitoring increment. It adds no dependencies, process enumeration, shell commands,
service control, database reader, collector, persistence, or write endpoint.

## Composition and contracts

`app.agent.WindowsMetricsDriver` is the injectable native boundary:

```python
class WindowsMetricsDriver(Protocol):
    @property
    def supported(self) -> bool: ...
    def system_times(self) -> SystemTimes: ...
    def physical_memory(self) -> PhysicalMemory: ...
```

`SystemTimes(idle, kernel, user)` contains cumulative unsigned 64-bit Win32
100-nanosecond counters. Kernel includes idle. `PhysicalMemory(total, available)`
contains byte counts. `NativeWindowsMetricsDriver` uses `GetSystemTimes` and
`GlobalMemoryStatusEx` through ctypes and loads them only when sampled. Before
and after CPU sampling, it checks `GetActiveProcessorGroupCount`: CPU is supported
only when exactly one processor group is active. More than one group yields null
CPU values and the fixed `cpu_scope_unsupported` issue; a failed group-count read
also makes CPU unavailable. Memory and disks are read independently. Microsoft
documents that `GetSystemTimes` covers only the calling thread's primary group
on hosts with more than 64 processors, so group-local counters cannot establish
whole-host utilization across worker threads. [GetSystemTimes documentation](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getsystemtimes),
[GetActiveProcessorGroupCount documentation](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getactiveprocessorgroupcount).

`WindowsMetricsReader(driver=None, disks=(), disk_usage=shutil.disk_usage, local_volume=None,
monotonic=time.monotonic, clock=UTC_clock, max_cpu_interval_seconds=120)` returns
`WindowsTelemetry`. The injected disk callable receives only configured roots;
it returns `total`, `used`, and `free` byte counters. Each Windows `DiskSource` must
name an absolute drive root such as `D:/`, with an opaque reference. Descendant
directories and UNC roots are rejected. At most 16 distinct disks are allowed.
Before each disk sample, the default `NativeLocalVolumeAdmission` requires
`GetDriveTypeW` to report `DRIVE_FIXED` and `QueryDosDeviceW` to identify a direct
native hard-disk volume. Mapped network drives, SUBST/device aliases, removable,
unknown and unsupported volumes fail closed before disk I/O. Admission is not cached.
The optional `local_volume` callable replaces this native boundary for synthetic
tests; POSIX fixture paths retain their existing absolute-path behavior.
[GetDriveTypeW documentation](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getdrivetypew),
[QueryDosDeviceW documentation](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-querydosdevicew).

CPU utilization is `100 * (delta_kernel + delta_user - delta_idle) /
(delta_kernel + delta_user)`. The actual measured monotonic interval is returned
in seconds. There is no blocking first-sample delay. First samples, read failures,
counter resets, nonpositive or nonfinite intervals/deltas, and intervals over the
configured maximum return null utilization and null interval with a fixed issue.
Failed reads discard the baseline. Valid reset/stale samples start a new baseline.
An observed idle interval can yield an actual zero; missing evidence never does.
Memory and disks remain independent when another source fails. Memory `used_bytes`
is physical total minus physical available, not commit, process memory or health.

The optional `network=NetworkInterfaceReader((NetworkInterfaceSource(alias, guid),
...))` argument adds at most eight explicitly configured interfaces, read through
`ConvertInterfaceGuidToLuid` and `GetIfEntry2` with no enumeration. Counters are
exact unsigned-64 decimal text under `WindowsTelemetry.network`, which is omitted
from the wire when no interface is configured. Upgrade the Console before enabling
interfaces on an agent. See [Windows network-interface counters](windows-network-metrics.md).

The optional `disk_latency=DiskLatencyReader((DiskLatencySource(alias, "D:"), ...))`
argument adds at most eight explicitly configured local volumes. Each existing read
performs one PDH raw collection of `\LogicalDisk(X:)\Avg. Disk sec/Read|Write`, with
no sleep or extra worker, and reports observed counter-delta means against a private
per-alias baseline. Aliases must differ from disk and network aliases. The key is
omitted from the wire when no volume is configured. Upgrade the Console before
enabling volumes. See [Windows logical-volume disk latency](windows-disk-latency.md).

The optional `handles=SystemHandleReader()` argument adds one system-wide open-handle
count from a single `GetPerformanceInfo` call per read. `psapi.dll` is loaded from
System32 only on Windows x64, after the published `PERFORMANCE_INFORMATION` layout is
verified. Only `HandleCount` is exported, as a point observation with no process
attribution, rate or health meaning. The key is omitted from the wire when the reader
is not configured. Upgrade the Console before enabling it. See
[Windows system handle count](windows-handles.md).

The optional `restart_indicators=RestartIndicatorReader()` argument adds
presence-only checks of three fixed local registry locations in the 64-bit view.
They run sequentially through `advapi32.dll`, loaded from System32, on Windows x64
only:

- two key-presence checks;
- one value-existence check that requests no value type, size or contents.

Each check is observed, not observed (that location only) or unknown with a fixed
reason. No path, name, value or native error is exported, and a present flag is not
a restart instruction. The key is omitted from the wire when the reader is not
configured. Upgrade the Console before enabling it. See
[Selected Windows restart indicators](windows-restart-indicators.md).

`LocalAgentReader(iis_pools=IisPoolReader((IisPoolSource(alias, label, pool), ...)))`
optionally adds two fixed `APP_POOL_WAS` PDH counters (state and total recycles) for at
most eight explicitly configured local ASCII pool names. Each counter needs a same-collection
backend-built `#1` probe to report `NO_INSTANCE` before its value is admitted. A reported
second instance withholds both facts. Pool names stay agent-local; aliases are unique and
labels are exactly distinct display text that never affects selection. The root
`iis_pools` key is separate from W3C `iis` and is omitted when not configured. A pool-only
agent is supported. Upgrade the Console before enabling it. Native target acceptance is
pending. See [IIS application pool state and recycle counts](iis-pool-monitoring.md).

`IisLogSource(resource_id, root: Path, relative_file: str, trusted_root=False)`
names one file under one operator-approved local absolute directory. The trust
flag is a deployment assertion, not an automatic ACL audit. `IisW3cReader(sources,
limits=None, clock=UTC_clock)` reads exactly those files. `IisW3cParser(limits=None)`
can independently project synthetic bytes with `parse(data, resource_id,
input_truncated=False, file_changed=False)`.

`LocalAgentReader(windows=reader_or_none, iis=reader_or_none, iis_pools=reader_or_none,
clock=UTC_clock)` implements `AgentReader.read() -> AgentTelemetry`. A disabled source is null;
configured source failure is an explicit unavailable report. A snapshot has an
aware UTC `checked_at`; Windows and IIS reports also retain their own check times.
Readers are synchronous. The optional HTTP factory runs the reader in FastAPI's
worker thread and admits only one source read at a time.

All returned Pydantic models forbid extra fields. Measurements identify their
units, use null for missing values, and expose source `completeness` as `complete`,
`partial`, or `unavailable`. `AgentIssue.code` comes from `IssueCode`; its computed
message comes from a fixed allowlist. CPU/memory/disks each have their own source
status; IIS reports status per configured file. No completeness flag establishes
health, access for another account, a rate, or a complete historical time window.

Every exported resource reference must match `resource-[0-9a-f]{8,32}`. Assign an
opaque random alias; never encode a hostname, username, path, URL or credential.
The package returns no root, filename, machine/user name, raw line, URL/query,
client IP, W3C header, exception text or request credential.

## IIS input and retention bounds

Default `IisReadLimits` values and supported maxima:

| Bound | Default | Maximum |
|---|---:|---:|
| Bytes read per file | 1 MiB | 1 MiB |
| Data rows scanned per file | 5,000 | 10,000 |
| Physical lines scanned, including comments | 10,000 | 20,000 |
| Latest records retained per file | 200 | 200 |
| UTF-8 bytes per physical line | 8,192 | 16,384 |
| Fields per header | 128 | 128 |
| Explicit files | 16 | 16 |

All limits must be positive integers. The byte cap is enforced before decoding;
there is no recursive scan or wildcard discovery. Reading starts at byte zero,
so a capped file reports only the latest records **within the scanned prefix**,
not the latest records in the entire log. `input_limit` and `record_limit` disclose
this restriction. There is no inferred coverage start/end or request rate.

Each `#Fields:` line replaces the field mapping, including malformed/duplicate
headers; rotated field order cannot reuse a preceding mapping. Comments and a
UTF-8 BOM are supported. Invalid UTF-8 is marked partial and decoded with replacement;
source text never reaches the response. Missing headers, row cardinality errors,
invalid UTC dates/times, oversized lines and malformed records make the file
incomplete. Rows without a valid date/time are omitted. Truncation drops an
unterminated final line. File size/mtime changes and short reads are disclosed.

Records retain only UTC timestamp, integer `duration_ms`, numeric HTTP status,
substatus and Win32 status, plus fixed patterns inferred solely from those codes:
`http_server_error`, `http_access_denied`, `http_not_found`, `http_timeout`, and
`win32_error`. These patterns are symptoms, not diagnoses. Duration and Win32
status are unsigned 32-bit integers, HTTP status is 100–599, and substatus is
0–999. Missing, negative, non-ASCII, fractional, nonfinite or out-of-range numbers
become null and mark the file partial. An observed numeric zero remains zero.

Records are sorted by UTC timestamp, newest first, with a cap per file. Readers
do not keep log content or history between calls. Only the Windows CPU baseline
is retained in memory. No raw files are copied or written.

## Trusted file boundary

No client can supply a filesystem path. Untrusted roots, relative roots, UNC
roots, absolute/drive-relative file names, empty/dot/traversal components, alternate
data streams, control characters and trailing-dot/space aliases are rejected
before any file open. Root paths and every directory component must also pass
the safe opener; choosing `trusted_root=True` does not bypass link checks.

On Windows, the same fixed, direct local-volume admission runs before any file API
or directory open. Each directory from the drive root onward is then opened with
`FILE_FLAG_OPEN_REPARSE_POINT` and without delete sharing. Handle attributes reject
reparse points, including symlinks/junctions, before descendants are opened. Those
directory handles stay open until the read ends, pinning the chain against ordinary
rename/replacement races. The leaf is opened read-only with the same reparse
restriction; its handle attributes and `GetFinalPathNameByHandleW` must match the
configured absolute file before any content is read. Verification failure closes
the handles and returns a fixed unavailable report. Denying delete sharing can
briefly prevent log rotation; writers may continue appending because read/write
sharing is allowed. Files under reparse-backed roots are deliberately rejected.

On POSIX test hosts, directory descriptors plus `O_NOFOLLOW`, `O_DIRECTORY` and a
regular-file `fstat` check anchor traversal. Platforms lacking these primitives
fail closed. No fallback follows a link. The boundary assumes the operating system
enforces its ordinary handle/ACL rules; it is not protection against a privileged
administrator, malicious kernel or hostile filesystem driver. Native Windows
behavior, log rotation and deployment ACLs require real-agent acceptance checks.

## Optional authenticated HTTP factory

```python
from pathlib import Path
from pydantic import SecretStr
from app.agent import (
    DiskSource, IisLogSource, IisW3cReader, LocalAgentReader, NetworkInterfaceReader,
    NetworkInterfaceSource, WindowsMetricsReader, create_agent_app,
)

# Operator-controlled configuration; obtain a separate secret from your secret
# manager. Never reuse a Portal token, Console cookie or browser credential.
reader = LocalAgentReader(
    windows=WindowsMetricsReader(
        disks=(DiskSource("resource-00000001", Path("D:/")),),
        # Optional; omit for no network evidence. The GUID stays agent-local.
        network=NetworkInterfaceReader((
            NetworkInterfaceSource("resource-00000003", operator_interface_guid),
        )),
    ),
    iis=IisW3cReader((
        IisLogSource("resource-00000002", Path("D:/approved-iis-logs"),
                     "u_ex261008.log", trusted_root=True),
    )),
)
app = create_agent_app(reader, read_credential=SecretStr(agent_secret))
```

This is a configuration example only; `agent_secret` and the operator-approved
interface GUID must be supplied securely by the deployment. Nothing in the package
installs or starts this app.

The factory exposes exactly `GET /v1/telemetry`, without documentation/OpenAPI
routes. It requires exactly one `X-Agent-Read-Key` header matching the separate
`SecretStr` credential using constant-time byte comparison before invoking the
reader. Configured secrets must be 32–256 printable ASCII characters without
whitespace; provisioning must generate at least 256 bits of entropy. Missing,
wrong, oversized or duplicate credentials return the same fixed 401.

Cookie/Origin headers are rejected even with a correct read key. There is no
CORS middleware, browser session, query parameter, client path, command runner
or mutation route. GET bodies are rejected: declared bodies fail before source
reading, and undeclared streams are counted without accumulating them, with a
512-byte cap and a two-second total receive deadline. Concurrent authenticated
reads receive a fixed busy 503. Source exceptions and invalid results return a
fixed 503 without exception details. A valid partial snapshot returns 200.

Every response is `no-store` with `nosniff`. JSON is serialized only from the
revalidated allowlisted DTO, then checked against `max_response_bytes` (default
and maximum 1 MiB; minimum 1 KiB). Oversized results yield a bounded fixed 503;
they are not silently truncated. Reader DTOs themselves cap files, disks and
records. This factory does not impose a cancellable OS I/O deadline: use trusted
local storage only, and verify native-call latency on the deployment host.

Optional response clock stamp: `create_agent_app(..., clock=UTC_clock)` (default
`datetime.now(UTC)`). The stamp is used only when the request carries exactly one
`X-Agent-Clock-Nonce` of 32 lowercase hex characters, checked after the credential,
browser, method and query checks and before body handling or reader work. A
duplicate, malformed, uppercase, comma-joined or oversized nonce returns the fixed 400. When the
eligible authenticated 200 telemetry response starts (after the reader returned),
the boundary echoes the nonce and adds `X-Agent-Response-Time` in the fixed form
`YYYY-MM-DDTHH:MM:SS.ffffffZ`. Rejections, busy, unavailable and response-limit
responses never carry it. Both reserved names are stripped case-insensitively from
anything the inner application sets. A clock fault (exception, naive or non-time
value) omits the pair and keeps the telemetry response. Without a nonce the response
is unchanged. The JSON body and every native `checked_at` stay as they are. See
`docs/host-clock-observations.md`.

Before deployment, provide verified TLS and a private network/firewall allowlist
between Console backend and agent, a dedicated least-privilege service identity
with read-only rights to the chosen logs, secure independent credential rotation,
and upstream header/connection/rate limits. Suppress access logs and server
version headers in the actual server configuration. The factory is not a public
internet authentication system and does not configure those host/network controls.

The Console transport independently authorizes a privileged source read before
looking up configuration or sending any backend agent credential.

## Protected Console transport

`app.monitoring.host_models` defines backend-only `ConfiguredHostSource(key,
connection)` and `ConfiguredHostReadGrant(source, portal_url, username)` models.
A connection is `HostConnectionSettings(base_url, read_key: SecretStr)`: the target
must be an origin-only HTTPS URL with no user info, path, query, fragment or encoded
ambiguity. The independent read key has the same 32–256 printable ASCII bound as
the standalone factory. Connection fields are excluded from model dumps/repr.
Source aliases match `[a-z][a-z0-9_-]{0,47}`; at most 16 sources and 256 distinct
grants are accepted. Grants must reference a configured source.

`HostMetricRuntime(sources, grants, http, gate, tls_context=context, clock=UTC_clock)`
accepts typed server configuration and a shared configured `httpx.AsyncClient` and
outbound gate. The context must require certificate verification and hostname
checks. The application composition must pass the **same context used to construct
that HTTP client**, including its configured CA bundle; the runtime cannot inspect
a client's private transport to prove that composition. Missing/unverified context
is setup-required and makes no agent request. The existing no-cookie request hook
must remain on the shared client.

The router supplies these protected read routes:

- `GET /api/monitoring/host-sources` returns only aliases granted to this exact actor.
- `GET /api/monitoring/host-metrics?source=alias` accepts exactly one alias, with no
  URL, path, credential, extra parameter or duplicate source parameter.

Both use the real `Reader`/`Ops` dependencies. The actor comes from the verified
session lease and the configured Portal, never request input. Canonical Portal
origin/base plus the **case-sensitive verified username** plus source alias must
match an explicit backend grant. An unauthorized or unknown alias gives the same
fixed 403 before the configuration accessor or transport runs. Anonymous requests
are rejected before input validation or configuration. The catalog applies the
same actor filter before inspecting an authorized source's setup state.

The runtime confirms the session before admission, after acquiring the shared
gate, before configuration/credential access, during streaming, and before returning
any result. Queueing, configuration, fixed GET, streaming, validation and close
share a ten-second total deadline. Its own admission gate limits agent reads to
four; pass the existing shared four-request gate so Portal and agent reads also
share the overall limit. Expiry/sign-out in the queue prevents configuration and
contact; expiry during an established read withholds its result.

Outbound requests use a standalone `httpx.Request` to avoid inherited cookies,
default authorization or browser headers. The only destination is the configured
origin's `/v1/telemetry`, with a header-only `X-Agent-Read-Key`, JSON accept type,
identity encoding, no redirects, no retries and no browser or Portal credential. It
also carries one fresh `X-Agent-Clock-Nonce` (not a credential; never stored, logged
or returned) unless the Console could not generate one.
Redirects and non-200 statuses yield fixed states; 401/403 indicate setup-required
agent authentication failure. Raw response bodies, locations, headers and errors
are never returned or logged. Content must be JSON with identity encoding; compressed
responses are rejected before decompression. Declared and streamed byte counts are
limited to 1 MiB, and every opened response is closed.

JSON duplicate fields, malformed encoding/types, nonfinite numbers and extra fields
are rejected. The transport verifies any wire issue message against its fixed typed
code, removes only the computed message field, then strictly revalidates
`AgentTelemetry`. It also checks numeric completeness/consistency, unique opaque
resource IDs, file/record attribution, record counts and status-derived fixed symptom
patterns. It does not accept agent-supplied provenance, scope or arbitrary disclosures.
Network items additionally require exact decimal counter text, fixed issue codes and
aliases unique across disks and interfaces; an unavailable interface makes the
result partial without discarding other evidence.

Every returned report check time must be aware, no older than 120 seconds and no
more than 30 seconds ahead of the Console clock; nested check times must also stay
within 30 seconds of the snapshot. IIS event timestamps may be older historical
records, but cannot be more than 30 seconds ahead of their report check time. These
are freshness/clock-sanity checks, not historical coverage claims. Synchronize the
deployment clocks; rejected samples become a fixed invalid-response unavailable
state rather than an apparent live sample. Internal consistency and measurement checks
now run before freshness. When only freshness fails, native telemetry and `sampled_at`
are still withheld, `failure` stays `INVALID_RESPONSE`, and the result's `checked_at`
is the read-completion time. A strictly bound response clock stamp may survive beside
it as a separately labelled observation (`docs/host-clock-observations.md`).

The Console result fixes provenance to `configured_authenticated_read_only_agent`
and scope to `local_windows_metrics_and_explicit_iis_files`. It records Console
`checked_at` separately from agent `sampled_at`. Disabled/unavailable/partial source
evidence remains explicit; a missing source or value is never a zero, empty healthy
source, inferred rate or diagnosis. A disabled agent returns setup-required, ordinary
transport faults return unavailable, and first CPU samples or missing/incomplete
configured sources return partial. The existing Console middleware supplies no-store.
This transport adds no persistence, collector, live tail or agent control.

The root application now supplies settings/router/lifespan wiring. Its composition
uses these fields and dependencies (outside the transport files):

```python
# Settings: default-deny backend JSON lists, excluded from repr/model dumps.
host_metric_sources: list[ConfiguredHostSource] = Field(
    default_factory=list, max_length=16, repr=False, exclude=True
)
host_metric_read_grants: list[ConfiguredHostReadGrant] = Field(
    default_factory=list, max_length=256, repr=False, exclude=True
)

# Inside the existing configured TLS HTTP-client lifespan:
app.state.host_metrics = HostMetricRuntime(
    configuration.host_metric_sources, configuration.host_metric_read_grants,
    client, request_gate, tls_context=tls_context,
)
# Include host_metrics.router and register its INPUT_ERROR in the existing
# register_input_errors call alongside the other safe router error mappings.
```

Use `CONSOLE_HOST_METRIC_SOURCES` and `CONSOLE_HOST_METRIC_READ_GRANTS` if adding these
fields to the existing `CONSOLE_` settings. Preserve private validation errors and
add startup checks for unique aliases/grants and configured source membership. No
default source or grant is permitted. The CA context comes from the existing
configured `CONSOLE_CA_BUNDLE`; it must trust the chosen private agent certificate.
Never put these connection settings or grants in frontend/browser configuration.

## Verification and remaining work

The focused tests use the actual W3C parser and temporary files, synthetic native
metrics/API returns, and in-process ASGI requests. They cover CPU first/reset/stale/
nonpositive/invalid semantics, native counter structure layout, unsupported multi-group
scope, failed/changing group-count reads, baseline discard, independent failures,
opaque output, header rotation, invalid numbers/encoding, input/record bounds,
traversal/untrusted-root rejection before open, reparse metadata, file change
disclosure, credential admission before source work, browser rejection, a bounded
undeclared body, safe partial responses and response-size rejection. Symlink tests
skip explicitly if the Windows account cannot create synthetic symlinks.

Run only this slice through the approved repository runner from the project root:

```text
python scripts/backend.py check --slice agent
```

Root ran that authorized bounded command: Ruff lint and formatting passed,
**91 tests passed and three synthetic symlink tests explicitly skipped**, with
one Starlette/httpx `TestClient` deprecation warning. The skips reflect missing
Windows symlink-creation privilege; synthetic reparse metadata checks still ran.
That evidence precedes the subsequent processor-group review correction and its
new synthetic regressions; the authorized focused gate must be rerun for that fix.

`tests/test_host_metric_api.py` additionally uses the actual Console application,
router, browser/session store and Ops actor composition with only synthetic agent
HTTP streams. It checks actor-filtered catalogs; pre-contact anonymous/exact actor/
Portal/case authorization; alias-only safe validation; fixed destination/auth without
cookies; disabled/partial setup; redirects/status/transport faults; huge/malformed/
encoded responses; fixed issue privacy; report-time and numeric consistency; stream
closure; ten-second admission budget; and sign-out/expiry while queued or reading.
Root must include this file plus the three new host production modules in the
approved bounded runner slice and rerun lint/format/tests. Those integration gates
are pending; no live agent transport is claimed.

`tests/fixture_host_metrics.py` supplies reusable UI evidence without native host
sampling. Use `async with fixture_host_runtime(portal_origin, console_origin,
request_gate) as runtime:` in a custom fixture lifespan and assign
`app.state.host_metrics = runtime`. `fixture_host_configuration(portal_origin)`
also returns the typed sources/grants for ordinary `create_app` test startup.
`fixture-owner` has `fixture-host-complete` and `fixture-host-partial` grants;
`fixture-reader` has only the partial source. Every request gets fresh typed
synthetic telemetry: actual WindowsMetricsReader counter deltas yield 36% over
four injected seconds, memory/disk reads use synthetic drivers, and the actual
W3C parser projects 200/403/500 statuses with 0/0/1500 millisecond durations.
The partial source has unavailable memory/disk values as null. MockTransport
returns an actual AsyncByteStream to the real HostMetricRuntime; no raw-byte
bound or production route/error registration is replaced. The API proof uses
the main-created router/runtime and replaces only agent HTTP.

The initial direct executable forms were blocked by lean-ctx's allowlist rejecting
`python.exe`. That restriction was preserved and those forms were not retried.
No live Windows metrics, IIS logs, Portal requests, host setting changes,
deployment, service registration or credential access were performed.

Remaining work includes the focused gate after the processor-group correction and
protected Console transport,
native Windows acceptance (real counter progression/API failures, processor-group
scope, file handles/reparse points and rotation),
operator-approved disk/log roots and ACLs, log-coverage/retention requirements,
TLS/private-network provisioning, and independent transport/composition review.
Broader monitoring sources and durable
history are outside this foundation.
