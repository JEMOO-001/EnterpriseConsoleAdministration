# Next monitoring increment: current native logging settings

Status: researched next acceptance draft; not implemented or verified.

After manual log-code filters are checked and committed, add an explicit current
logging-settings read for Portal and configured Server aliases. This supplies
actual collection-level and retention evidence before the product's temporary
detailed-logging workflow is built. It does not fulfill that governed write feature.

Esri documents a fixed authenticated GET `logs/settings` for both
[Portal](https://developers.arcgis.com/rest/enterprise-administration/portal/log-settings/)
and [Server](https://developers.arcgis.com/rest/enterprise-administration/server/logssettings/).
The native response contains a settings object with logging level and retention;
Server can also report an error-report count. Directory paths are private and must
be withheld. Current REST privilege listings do not establish live 11.4 access.

Reuse current source registration, credential/session confirmation, fixed verified
transport, request tracing and safe error projection. Accept configured aliases
only; refuse Console/IIS and unsupported fields before source access. Bound the
whole request including admission and final source/session confirmation. Do not
change log directory, level, retention or error-report limits during this read.

Project only recognized native logging levels and strict bounded integer settings,
with explicit missing/invalid evidence; no default inferred from documentation.
No raw upstream settings/path/credential is public or retained. Source registration
changes and late session expiry/cancellation withhold the result. A safe captured
current value is not a logging-history or event-coverage guarantee.

Use a small remote-only manual panel with native labels, captured source/time,
unknown values and read outcome. Preserve account/selection cache isolation and
abort handling. Avoid a control promising detailed logging before apply/authorization,
durable automatic restoration and recovery are implemented.

Proof must cover fixed native paths/params, safe settings projection, missing/invalid
fields, unsupported-source refusal, original transport/admission boundaries,
registration/session changes, cancellation and preserved Logs Center behavior.
Use synthetic fixtures; mounted and live compatibility remain separate checks.

The eventual 15-minute detailed-logging workflow remains owed under specification
8.3: explicit preview and Console authorization, supported native apply, durable
restoration job that survives restart, conflict detection, audit and recovery.
No live mutation is authorized by this draft.
