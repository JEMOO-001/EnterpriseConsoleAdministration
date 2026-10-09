# Optional SQL Server aggregate transport

`SqlServerMetricTransport` supplies the existing
`NativeMetricAdapter("sqlserver", transport)` boundary. It runs the fixed
`SQLSERVER_PREFLIGHT` and `SQLSERVER_METRICS` plans for server majors 15, 16 and
17. This local transport increment does not establish a working installation,
production TLS, native database observations or whole-product readiness.

Each read starts one owned isolated Python worker. The worker announces readiness
before receiving bounded backend configuration through its stdin pipe; passwords
and connection strings are never arguments, environment additions, application
logs or files. The child receives an explicit small environment allowlist, and
stderr is discarded. Python cannot guarantee erasure of immutable credential
strings from process memory.

The service retains its ten-second overall budget, including queueing and
configuration access. The transport's asynchronous read has a ten-second budget,
with creation plus readiness sharing three seconds, connect/fetch phase limits
of three seconds and graceful cleanup of one second. Once the process handle is
delivered, cancellation, deadline, broken IPC or cleanup failure causes a kill of
only that owned child, with confirmed exit required. Repeated cancellation is
held during the separately bounded one-second reap and then propagated. An
unconfirmed exit is an explicit safe failure, or a fixed cleanup warning when
preserving an earlier failure. Killing closes the client's socket; server session
reclamation follows the server's schedule.

Windows asyncio process creation can enter an untimed cleanup wait before pipe
setup completes. The shared `NativeWorkerStarter` therefore retains the prepared
credential-free creation task without cancelling it, returns a bounded safe
startup failure/cancellation and quarantines further starts on that transport.
The process has not been confirmed exited when this uncertain startup returns.
When setup resumes and supplies the late child handle, the owner kills it before
any await and performs bounded reap. A failed late exit remains explicitly
unconfirmed; its handle stays owned and the transport stays quarantined, without
unbounded retry. No credential frame is sent during uncertain startup. This is
an asynchronous caller/ownership boundary, not a guarantee that synchronous OS
`CreateProcess` can be interrupted or that children cannot survive an OS crash.
See the reviewed CPython3.14 [Windows creation path](https://github.com/python/cpython/blob/v3.14.0/Lib/asyncio/windows_events.py)
and [subprocess pipe setup](https://github.com/python/cpython/blob/v3.14.0/Lib/asyncio/base_subprocess.py).

## Native connection and permissions

The driver name is fixed to `ODBC Driver 18 for SQL Server`. Backend configuration
contains a plain DNS/IPv4 host, separate TCP port, database, SQL username and
password. DNS may resolve IPv6, but literal IPv6 formatting and certificate-name
behavior remain outside the locally established native contract and are refused.
Named instances, DSNs, driver paths, integrated identity,
caller SQL and arbitrary ODBC options are refused. Values use the Microsoft
[ODBC brace grammar](https://learn.microsoft.com/en-us/openspecs/sql_server_protocols/ms-odbcstr/55953f0e-2d30-4ad4-8e56-b4207e491409),
including doubled closing braces, so credential delimiters remain values.

`Authentication=SqlPassword`, `Encrypt=yes`, `TrustServerCertificate=no` and
`HostnameInCertificate=<configured host>` are fixed. ODBC18 checks the trusted
chain and expected server name. Windows ODBC uses the operating system trust
store; this implementation does not pass Python's `CONSOLE_CA_BUNDLE` to ODBC.
`Encrypt=Strict` selects TDS 8 and is not used for the SQL Server 2019 plan.
See Microsoft's [ODBC18 options](https://learn.microsoft.com/en-us/sql/connect/odbc/dsn-connection-string-attribute?view=sql-server-ver17).

The worker disables `pyodbc.pooling` before enumerating installed drivers or
connecting. It checks for the exact ODBC18 driver in the child, then creates a
fresh connection with `autocommit=False`, `readonly=True` and a login timeout.
Each new cursor receives a bounded query timeout. The supervisor's deadline is
the hard boundary when native calls ignore those timeouts. These pyodbc APIs are
documented in its [module source](https://github.com/mkleehammer/pyodbc/blob/5.3.0/src/pyodbcmodule.cpp),
[connection source](https://github.com/mkleehammer/pyodbc/blob/5.3.0/src/connection.cpp)
and [cursor source](https://github.com/mkleehammer/pyodbc/blob/5.3.0/src/cursor.cpp).

SQL Server has no general server-enforced READ ONLY transaction here.
`SQL_ATTR_ACCESS_MODE=SQL_MODE_READ_ONLY` is an ODBC optimization hint; the driver
is not required to prohibit updates. The account must separately receive only
the necessary monitoring permissions, and this worker admits only the two fixed
SELECT plans, once each per read. It attempts rollback and close on normal
completion and reported failure; neither operation can outlive bounded process
cleanup. Microsoft describes the actual [access-mode limits](https://learn.microsoft.com/en-us/sql/odbc/reference/syntax/sqlsetconnectattr-function?view=sql-server-ver17).

The existing preflight distinguishes `VIEW SERVER STATE` for major 15 from
`VIEW SERVER PERFORMANCE STATE` for 16/17. A denied preflight reports
`PRIVILEGES_REQUIRED`; other native errors expose only fixed classified codes,
without SQLSTATE diagnostics, SQL, connection strings or native message text.
Exact Portal/account/source grants remain the service's admission boundary before
configuration or worker contact.

## Exact values and bounded IPC

IPC frames are limited to 64 KiB requests and 16 KiB replies. Duplicate JSON keys,
JSON floats, malformed/truncated frames, extra operations and response columns
are rejected. Fixed query columns contain only integer/Decimal aggregates and an
aware UTC timestamp. Fetches have a two-row ceiling; the adapter requires exactly
one scalar row, so excess rows cannot be truncated into a valid observation.
Unexpected extra result sets also fail. Null stays unknown and zero stays zero.

The fixed query casts its native UTC observation to `datetimeoffset(6)`.
SQL Server's default datetimeoffset/SYSUTCDATETIME precision has seven fractional
digits; choosing scale 6 on the server produces a native value that Python can
represent exactly at microsecond precision. See Microsoft's
[SYSUTCDATETIME](https://learn.microsoft.com/en-us/sql/t-sql/functions/sysutcdatetime-transact-sql?view=sql-server-ver17)
and [datetimeoffset scale](https://learn.microsoft.com/en-us/sql/t-sql/data-types/datetimeoffset-transact-sql?view=sql-server-ver17)
documentation.

The type-155 converter decodes exactly 20 bytes using `<6hI2h` and requires a zero
UTC offset and a fraction divisible by 1000. Invalid dates, oversized fractions,
non-UTC offsets and submicrosecond remainders fail instead of being truncated or
replaced with the current time. The binary layout follows Microsoft's
[ODBC datetimeoffset structure](https://learn.microsoft.com/en-us/sql/relational-databases/native-client-odbc-date-time/data-type-support-for-odbc-date-and-time-improvements?view=sql-server-ver15)
and pyodbc's [output-converter documentation](https://github.com/mkleehammer/pyodbc/wiki/Using-an-Output-Converter-function).

## Optional dependency and remaining setup

The worker accepts only `pyodbc==5.3.0`. Its official release metadata declares
Python >=3.9 and no Python runtime dependencies; Windows supplies the ODBC driver
manager separately. The Windows x64 CPython 3.14 wheel is
`pyodbc-5.3.0-cp314-cp314-win_amd64.whl`, SHA256
`58635a1cc859d5af3f878c85910e5d7228fe5c406d4571bffcdd281375a54b39`.
This is the ordinary CPython ABI, distinct from the free-threaded `cp314t` wheel.
See [PyPI 5.3.0 files](https://pypi.org/project/pyodbc/5.3.0/) and the official
[package declaration](https://github.com/mkleehammer/pyodbc/blob/5.3.0/pyproject.toml).
The backend `sqlserver` extra pins this version. `backend/requirements-sqlserver.lock`
is a hash-checked Windows x64 ordinary CPython3.14 overlay after the development
lock; other interpreter/platform combinations require their own wheel resolution.
Root independently downloaded the official wheel into memory and verified its
SHA256, ABI tag and METADATA: Python>=3.9, no runtime dependency closure.
It was not installed. A workspace-only installation uses
`python -m pip --python .venv install --require-hashes --only-binary=:all: --no-deps -r backend/requirements-sqlserver.lock`.
Then check dependency consistency, audit the installed overlay and restart the
backend. Install the native ODBC18 host prerequisite separately through the
approved environment setup process; this lock does not install or grant it.

Microsoft's current Windows ODBC18 GA release is 18.7.1.1, released September 7,
2026, according to its [download page](https://learn.microsoft.com/en-us/sql/connect/odbc/download-odbc-driver-for-sql-server?view=sql-server-ver17).
This transport requires the ODBC18 family by its fixed registered name; it does
not identify or attest the installed binary's patch version. Neither optional
package nor native driver was installed by this implementation, and no optional
overlay vulnerability audit was run.

Deployment still requires the compatible Python wheel, matching native ODBC18
driver, operating-system trust configuration, certificate matching the configured
host, a separately granted monitoring account, a subprocess-capable event loop
and real native TLS/query/permission/cleanup verification. Catalog composition
can detect Python package metadata without contacting ODBC; actual native driver
availability is checked inside the supervised read. No database or Portal was
contacted during this increment.

## Local verification

Focused gate: `python scripts/backend.py format --slice sqlserver`, then
`python scripts/backend.py check --slice sqlserver`.
The transport gate after the startup correction on 2026-10-09 passed101 tests in
11.60 seconds, with Ruff and seven-file formatting clean.

The local cases exercise the real worker loop through a synthetic pyodbc seam
and actual child processes. They cover fixed options and query limits, credential
escaping/privacy, exact integers/Decimal/UTC/null/zero, malformed IPC, missing
drivers, capability refusals, startup/read/cursor/rollback/close hangs,
cancellation, bounded repeated cancellation, kill/reap and unconfirmed exit. The
Windows startup regressions use actual child processes with pipe setup gated
after process creation: they prove bounded caller outcomes, withheld credentials,
quarantine and owned late kill/reap after setup resumes.
These are synthetic process and contract proofs, not installed-driver or native
TLS/database evidence.

Root composition adds the exact optional distribution using metadata-only
detection, without native import/enumeration in the service process. Missing
drivers precede invalid nonsecret configuration consistently in catalog/read;
current exact grants precede private configuration/contact. The new51composition
cases intercept every subprocess start and preserve actual runtime/policy/adapter
selection. The combined `sqlserver-setup` gate passed183cases with Ruff and
twelve-file format clear. Independent transport review reran152SQL cases with
eight-file format clear; independent review also cleared the composition source.
The shared startup owner is also integrated into Oracle; root and independent
Oracle setup gates passed178cases including three actual startup regressions.
No whole-roadmap consolidated gate or native connection is established here.
