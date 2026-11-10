# Confirmed environment

The user confirmed on 2026-10-20 that their database is **SQL Server**.

| Area | Confirmed scope |
|---|---|
| ArcGIS | Enterprise 11.4 at `https://portal.example.com/portal` |
| Host platform | Windows |
| User database / database monitoring target | SQL Server; version, authentication mode and connection details are not yet provided |
| Console history and audit storage | Separate application storage; the code defaults to local SQLite. The current runtime configuration was not inspected. |

SQL Server monitoring is already implemented behind the fixed, supervised native
transport. Its driver, TLS, permissions and actual native connection still require
environment acceptance. See [SQL Server transport and setup](sqlserver-transport.md).
Do not infer those checks have passed from synthetic tests.

The Console also supports an optional PostgreSQL history backend. Previous
PostgreSQL query-compilation and pending-acceptance notes describe that optional
implementation; they do not establish PostgreSQL in the user's environment or make
it a prerequisite for this setup. SQL Server monitoring does not currently make
SQL Server a supported Console-history storage backend. No storage migration,
driver installation, credential acquisition or runtime configuration change is
authorized by this clarification.

Future handoffs should name **SQL Server native monitoring acceptance** when
describing this environment. Keep optional-backend compatibility proof separate
from the user's deployment requirements.
