# Optional Oracle aggregate transport

Oracle uses the pinned optional `oracle` backend extra (`oracledb==26.0.0`, Thin
asyncio) for fixed Oracle19c aggregate plans. PostgreSQL remains the
default installed reader. SQL Server still requires a separately implemented
native transport. Driver absence or a different installed Oracle version keeps
the Oracle catalog at `DRIVER_NOT_CONFIGURED`.

Install the optional extra in the workspace virtual environment before enabling
an Oracle source. Dependencies must be locked and audited for the chosen
deployment. No Oracle driver installation or live handshake has yet been verified
for this increment. Configure the database source and exact Portal-account read
grant as in database-metrics.md; Portal privileges do not grant database access.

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

The supervisor bounds startup, frames, native phases and cleanup. Native cancellation
can enter an untimed reset in this driver, so deadline/cancellation/protocol failures
kill the owned child and wait for confirmed exit. Graceful close attempts rollback
and close; cancellation during graceful exit cannot skip termination. Cancellation
can be held for at most the two-second reap window after kill. Unconfirmed process
exit withholds success; fixed cleanup warnings contain no driver text or credentials.
The database service has a ten-second read budget, plus bounded process cleanup.

OS termination failure can leave a worker alive and is reported. A backend hard
crash has no OS lifetime tie for a hung child. Killing the child closes its socket;
server-side read-only session cleanup timing is unverified. No instant server
rollback guarantee is made. Windows requires an event loop supporting subprocesses;
unsupported selector loops fail with `DRIVER_NOT_CONFIGURED`.

Root reproduced144Oracle cases from Claude's corrected delivery, including actual synthetic
child processes, native reset hangs, graceful exit cancellation, repeated cancellation,
failed kill, malformed IPC and DN refusal. The independent database integration gate
passed247cases. Consolidated verification remains pending. Synthetic tests do not establish real Oracle TLS, NUMBER or timestamp
compatibility; deployment-native verification remains a separate requirement.
