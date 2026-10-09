# Optional Oracle aggregate transport

Oracle uses the pinned optional `oracle` backend extra (`oracledb==26.0.0`, Thin
asyncio) for fixed Oracle19c aggregate plans. PostgreSQL remains the
default installed reader. SQL Server has its own optional isolated
[transport](sqlserver-transport.md). Driver absence or a different installed Oracle version keeps
the Oracle catalog at `DRIVER_NOT_CONFIGURED`.

`backend/requirements-oracle.lock` is the exact, hash-pinned overlay for the
`requirements-dev.lock` environment (CPython 3.14, Windows `win_amd64` wheels):
`oracledb==26.0.0`, `cryptography==50.0.2`, `cffi==2.1.1`, `pycparser==3.1` and the
already pinned `typing_extensions==4.16.0`. It was resolved from official PyPI JSON
and PEP 658 wheel metadata; the closure is oracledb -> cryptography>=3.2.1 and
typing_extensions>=4.14.0, cryptography -> cffi>=2.0.0, cffi -> pycparser. Other
platforms or Python versions need their own resolution. From the repository root,
after the development lock, install with the workspace interpreter:
`.venv\Scripts\python.exe -m pip install --require-hashes --only-binary=:all: --no-deps -r backend\requirements-oracle.lock`,
then run `.venv\Scripts\python.exe -m pip check` and `python scripts/backend.py audit`. Restart the
backend afterwards: installed-driver detection runs when the runtime is composed.
The overlay has not been installed or audited in this workspace, and no live
handshake has been verified. Configure the database source and exact Portal-account
read grant as in database-metrics.md; Portal privileges do not grant database access.

`tests/test_database_metric_native_adapters.py` is a composition proof only. It
injects importlib driver availability and intercepts worker starts: Oracle is composed
only for the exact `26.0.0` distribution, absent or mismatched drivers and missing or
invalid DNs stay `DRIVER_NOT_CONFIGURED`, unauthorized actors see no source and start
no worker, and catalog/result JSON never carries host, service, user, credential or DN.
It does not install, import or contact the real driver, TLS endpoint or database.
Catalog setup checks also apply the same supported username/service-name grammar
as reads. Missing drivers take precedence in both paths; an invalid identifier
with an installed driver reports `NOT_CONFIGURED` before a worker can start.

Root independently compared all five fixed wheel SHA-256 values and dependency
metadata with official PyPI on 2026-10-09. The updated composition suite has 31
cases; root and independent `oracle-setup` checks passed 175 cases including the
144 existing Oracle transport/worker cases. The earlier database gate passed 276
cases before two added absent-driver identifier cases. Metadata and synthetic
composition proof do not replace installation, dependency audit or native checks.

Oracle connection fields use a separate host, port, service name, username and
secret password. Proxy users, DSN/descriptor syntax, SQL, wallet paths and arbitrary
driver options are excluded. Add backend-only `oracle_server_cert_dn`, for example
`CN=db.example,O=Example,C=EG`, matching the deployment's trusted server subject.
Missing, duplicate, escaped, wildcard or ambiguous subject attributes fail closed
before a worker starts or credentials are sent. Values are bounded; `CN` is
required and supported attributes are `CN/O/OU/C/L/ST/DC` once each. The expected
DN is excluded from model serialization and never accepted through HTTP.

The26.0.0 driver disables Python hostname checking and instead compares parsed
certificate subject attributes with the configured DN. This adapter requires
that explicit subject-DN match plus a fresh trusted CA context with
`CERT_REQUIRED`, TLS1.2 minimum and TCPS. Subject matching is not certificate-byte
pinning. The driver ignores some numeric OID attributes and collapses duplicate
attributes in the server subject; deployment certificate review remains required.

Each read owns one isolated interpreter process. Credentials travel only through
bounded memory pipes after worker readiness; they are absent from process arguments,
environment, files and logs. Fixed query IDs run `SET TRANSACTION READ ONLY` first,
then read at most two rows and24columns with per-statement exact decimal handling.
Arbitrary native text, driver exceptions and floating NUMBER conversions are refused.

The supervisor bounds asynchronous caller startup, frames, native phases and cleanup.
Creation and readiness share one startup deadline. The shared `NativeWorkerStarter`
does not cancel process creation into asyncio's untimed Windows pipe-cleanup wait.
On a missed deadline/cancellation before ownership is delivered, it withholds
credentials, retains the pending creation and quarantines new starts on that
transport. A late delivered child is killed before bounded held-cancellation reap;
an unconfirmed exit retains the owned process handle and keeps quarantine.
Synchronous OS process creation cannot be preempted by this asynchronous deadline.
Readiness requires the exact boolean True frame before any credential exchange.
Native cancellation
can enter an untimed reset in this driver, so deadline/cancellation/protocol failures
kill the owned child and wait for confirmed exit. Graceful close attempts rollback
and close; cancellation during graceful exit cannot skip termination. Cancellation
can be held for at most the two-second reap window after kill. Unconfirmed process
exit withholds success; fixed cleanup warnings contain no driver text or credentials.
The database service has a ten-second read budget, plus bounded process cleanup.

OS termination or unresolved creation failure can leave a worker alive and is
reported through fixed warnings and a safe failure. A backend hard
crash has no OS lifetime tie for a hung child. Killing the child closes its socket;
server-side read-only session cleanup timing is unverified. No instant server
rollback guarantee is made. Windows requires an event loop supporting subprocesses;
unsupported selector loops fail with `DRIVER_NOT_CONFIGURED`.

Root reproduced144Oracle cases from Claude's corrected delivery, including actual synthetic
child processes, native reset hangs, graceful exit cancellation, repeated cancellation,
failed kill, malformed IPC and DN refusal. The independent database integration gate
passed247cases. Consolidated verification remains pending. Synthetic tests do not establish real Oracle TLS, NUMBER or timestamp
compatibility; deployment-native verification remains a separate requirement.

The2026-10-09 startup correction passed root and independent `oracle-setup` gates:
178cases, Ruff and eleven-file format clear. Three new actual synthetic-child
regressions cover Windows creation pipe stalls on timeout/cancellation, no
credential writes, quarantine, confirmed late exit and integer-ready refusal.
This preserves the earlier144transport/worker and31composition cases; it does
not establish real Oracle installation or native compatibility.
