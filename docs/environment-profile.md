# Reference deployment

The shape the console is built and tested against.

| Area | Scope |
|---|---|
| ArcGIS | Enterprise 11.4 |
| Host platform | Windows |
| User database / database monitoring target | SQL Server |
| Console history and audit storage | Separate application storage; the code defaults to local SQLite, PostgreSQL is supported for a durable deployment |

SQL Server monitoring is implemented behind the fixed, supervised native transport. Its
driver, TLS, permissions and the native connection still require environment acceptance;
see [SQL Server transport and setup](sqlserver-transport.md). Synthetic tests do not
establish that those checks have passed.

The Console also supports an optional PostgreSQL history backend. That backend is a
supported option, not a prerequisite: SQL Server monitoring does not make SQL Server a
supported Console-history storage backend, and the default SQLite file is development
storage rather than a durable deployment.
