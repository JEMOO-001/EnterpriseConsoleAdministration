# Approved Claude review: native logging-settings read

Status: scoped review completed read-only on 2026-10-10 with the signed-in Claude
Code subscription, Opus5.5 and Extra High effort. The reported stale-refetch issue
is resolved and regression-tested. This authorization has been consumed; this
brief does not authorize another or broader source transfer.

The user explicitly approved this scoped review and reading the Claude delegation
instructions on 2026-10-10. Send only the allowlist below through the signed-in
Claude Code subscription. It contains no credentials or runtime data. Local
implementation/testing continues independently.

## Task

Use the signed-in Claude Code subscription, the requested Opus 5.5 model and
Extra High effort if the installed client supports them. Review the current
logging-settings increment for correctness, security and maintainability. Return
specific findings and suggested small corrections; root remains responsible for
reviewing and applying changes. Do not use paid API credentials or overage, install
tools, change host settings, contact any live Portal/Server/database, mutate an
external system or send notifications.

## Source scope

Only these implementation files and synthetic tests are approved for transmission:

- `backend/app/monitoring/log_settings_models.py`
- `backend/app/monitoring/log_settings.py`
- `backend/app/api/log_settings.py`
- `backend/tests/test_monitoring_log_settings.py`
- `backend/tests/test_monitoring_log_settings_api.py`
- `frontend/src/api/log-settings.ts`
- `frontend/src/features/monitoring/useLogSettings.ts`
- `frontend/src/features/monitoring/LogSettingsPanel.tsx`
- `frontend/src/features/monitoring/LogSettingsResults.tsx`
- `frontend/src/features/monitoring/native-setting-format.ts`
- `frontend/tests/log-settings.test.ts`

Include this brief, `docs/log-settings-read.md`, project development/security
instructions and the minimal changed composition excerpts from MonitoringService,
the API router registration, operation classification, LogsPage, App route and
private cache-family registration. Do not transmit other repository files without
an additional scope decision. Exclude `.env` files, credentials, runtime databases,
logs, browser/session data and account details. Synthetic tokens in synthetic tests
are fixtures; they must never be substituted with real credentials.

## Review focus

The read accepts one configured Portal or Server alias and uses fixed native
settings paths. Original credential/session confirmation, transport, shared
admission and native observation must remain effective. Private current Portal
organization/Server registration witnesses are checked around the read; source
changes or ended sessions withhold the entire result. One 90-second budget includes
final verification. No source directory, raw settings or credentials are public
or retained.

The DTO distinguishes reported, missing and invalid fields, preserves native zero,
and marks the Server-only error-report count inapplicable for Portal. Unavailable
reads cannot become invented successful values. The React action stays manual,
source/account scope and abort behavior are preserved, and trace links use only
actual valid Console response headers. Lazy-loading Logs Center retains existing
session boundaries. Temporary detailed logging and durable restoration are
separate unfinished work; this read must not promise those controls.
