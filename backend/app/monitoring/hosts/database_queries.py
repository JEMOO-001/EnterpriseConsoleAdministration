"""Fixed scalar query plans; no caller SQL, identifiers or connection strings are interpolated."""

from enum import Enum
from types import MappingProxyType


class DatabaseQuery(Enum):
    POSTGRES_PREFLIGHT = "postgres_preflight"
    POSTGRES_METRICS = "postgres_metrics"
    SQLSERVER_PREFLIGHT = "sqlserver_preflight"
    SQLSERVER_METRICS = "sqlserver_metrics"
    ORACLE_PREFLIGHT = "oracle_preflight"
    ORACLE_METRICS = "oracle_metrics"


QUERY_SQL = MappingProxyType(
    {
        DatabaseQuery.POSTGRES_PREFLIGHT: """
        SELECT current_setting('server_version_num')::integer AS version,
               pg_has_role(current_user, 'pg_read_all_stats', 'USAGE') AS can_read_all,
               current_setting('track_activities') = 'on' AS track_activities,
               current_setting('track_counts') = 'on' AS track_counts
        LIMIT 1
    """,
        DatabaseQuery.POSTGRES_METRICS: """
        WITH activity AS (
            SELECT COUNT(*) AS sessions_total,
                COUNT(*) FILTER (WHERE state = 'active') AS sessions_active,
                COUNT(*) FILTER (WHERE state = 'idle') AS sessions_idle,
                COUNT(*) FILTER (WHERE state = 'idle in transaction') AS sessions_idle_in_transaction,
                COUNT(*) FILTER (WHERE state = 'idle in transaction (aborted)') AS sessions_idle_in_transaction_aborted,
                COUNT(*) FILTER (WHERE state = 'fastpath function call') AS sessions_fastpath,
                COUNT(*) FILTER (WHERE state = 'disabled') AS sessions_disabled,
                COUNT(*) FILTER (WHERE state IS NULL OR state NOT IN
                    ('active', 'idle', 'idle in transaction', 'idle in transaction (aborted)',
                     'fastpath function call', 'disabled')) AS sessions_unknown,
                COUNT(*) FILTER (WHERE cardinality(pg_blocking_pids(pid)) > 0) AS sessions_blocked,
                COUNT(*) FILTER (WHERE state = 'active' AND
                    clock_timestamp() - query_start > interval '30 seconds') AS active_queries_over_30_seconds
            FROM pg_stat_activity
            WHERE datname = current_database() AND backend_type = 'client backend'
                AND pid <> pg_backend_pid()
        )
        SELECT activity.*, xact_commit AS transactions_committed,
            xact_rollback AS transactions_rolled_back, deadlocks,
            blks_hit AS cache_blocks_hit, blks_read AS disk_blocks_read,
            pg_database_size(current_database()) AS database_size_bytes,
            stats_reset AS stats_reset_at, clock_timestamp() AS sampled_at
        FROM pg_stat_database CROSS JOIN activity
        WHERE datname = current_database()
        LIMIT 2
    """,
        DatabaseQuery.SQLSERVER_PREFLIGHT: """
        SELECT CAST(SERVERPROPERTY('ProductMajorVersion') AS int) AS version,
            CASE WHEN CAST(SERVERPROPERTY('ProductMajorVersion') AS int) >= 16
                THEN HAS_PERMS_BY_NAME(NULL, NULL, 'VIEW SERVER PERFORMANCE STATE')
                ELSE HAS_PERMS_BY_NAME(NULL, NULL, 'VIEW SERVER STATE') END AS can_read_all
    """,
        DatabaseQuery.SQLSERVER_METRICS: """
        SELECT COUNT_BIG(*) AS sessions_total,
            COUNT_BIG(CASE WHEN status = 'Running' THEN 1 END) AS sessions_active,
            COUNT_BIG(CASE WHEN status = 'Sleeping' THEN 1 END) AS sessions_idle,
            COUNT_BIG(CASE WHEN status = 'Dormant' THEN 1 END) AS sessions_dormant,
            COUNT_BIG(CASE WHEN status = 'Preconnect' THEN 1 END) AS sessions_preconnect,
            COUNT_BIG(CASE WHEN status NOT IN ('Running', 'Sleeping', 'Dormant', 'Preconnect')
                OR status IS NULL THEN 1 END) AS sessions_unknown,
            (SELECT COUNT_BIG(DISTINCT session_id) FROM sys.dm_exec_requests
                WHERE database_id = DB_ID() AND session_id <> @@SPID AND blocking_session_id > 0)
                AS sessions_blocked,
            (SELECT COUNT_BIG(*) FROM sys.dm_exec_requests
                WHERE database_id = DB_ID() AND session_id <> @@SPID AND total_elapsed_time > 30000)
                AS active_requests_over_30_seconds,
            (SELECT SUM(CAST(size AS bigint)) * 8192 FROM sys.database_files WHERE type IN (0, 1))
                AS database_allocated_bytes,
            CAST(TODATETIMEOFFSET(SYSUTCDATETIME(), '+00:00') AS datetimeoffset(6)) AS sampled_at
        FROM sys.dm_exec_sessions
        WHERE database_id = DB_ID() AND is_user_process = 1 AND session_id <> @@SPID
    """,
        DatabaseQuery.ORACLE_PREFLIGHT: """
        SELECT TO_NUMBER(REGEXP_SUBSTR(version, '^[0-9]+')) AS version FROM v$instance
        FETCH FIRST 2 ROWS ONLY
    """,
        DatabaseQuery.ORACLE_METRICS: """
        SELECT COUNT(*) AS sessions_total,
            COUNT(CASE WHEN status = 'ACTIVE' THEN 1 END) AS sessions_active,
            COUNT(CASE WHEN status = 'INACTIVE' THEN 1 END) AS sessions_inactive,
            COUNT(CASE WHEN status = 'KILLED' THEN 1 END) AS sessions_killed,
            COUNT(CASE WHEN status = 'CACHED' THEN 1 END) AS sessions_cached,
            COUNT(CASE WHEN status = 'SNIPED' THEN 1 END) AS sessions_sniped,
            COUNT(CASE WHEN status NOT IN ('ACTIVE', 'INACTIVE', 'KILLED', 'CACHED', 'SNIPED')
                OR status IS NULL THEN 1 END) AS sessions_unknown,
            COUNT(CASE WHEN blocking_session_status = 'VALID' THEN 1 END) AS sessions_blocked,
            COUNT(CASE WHEN blocking_session_status = 'UNKNOWN' THEN 1 END) AS sessions_blocking_unknown,
            COUNT(CASE WHEN status = 'ACTIVE' AND (SYSDATE - sql_exec_start) * 86400 > 30
                THEN 1 END) AS active_queries_over_30_seconds,
            SYSTIMESTAMP AT TIME ZONE 'UTC' AS sampled_at
        FROM v$session
        WHERE type = 'USER' AND con_id = TO_NUMBER(SYS_CONTEXT('USERENV', 'CON_ID'))
            AND sid <> TO_NUMBER(SYS_CONTEXT('USERENV', 'SID'))
    """,
    }
)

POSTGRES_SETUP_SQL = (
    "SET TRANSACTION READ ONLY",
    "SET LOCAL statement_timeout = '3000ms'",
    "SET LOCAL lock_timeout = '1000ms'",
)
