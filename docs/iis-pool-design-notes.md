# IIS pool monitoring: controller source findings — 2026-10-21

Design only, NOT implemented or accepted. Latest human permits Codex direct work
while Claude is limited. Specification3.3 gateway pool state/recycles is genuinely
absent from current LocalAgentReader/WindowsTelemetry/host views. Preserve existing
Windows/IIS W3C reads and all source, native-action, privacy/tool/usage exclusions.

## Primary-source distinction resolved

Microsoft WMI ApplicationPool.GetState uses0–4. It is a different API from the
APP_POOL_WAS performance-counter state; never reuse that mapping for PDH:
https://learn.microsoft.com/en-us/iis/wmi-provider/applicationpool-getstate-method

IBM's official IIS agent attribute reference explicitly ties its seven-state enum
to Perfmon APP_POOL_WAS / Current Application Pool State:1uninitialized,
2initialized,3running,4disabling,5disabled,6shutdown-pending,7delete-pending. The
same reference ties Total Application Pool Recycles to that object's counter and
describes a count since the service started. These are IBM interoperability docs,
NOT Microsoft normative semantics or current-target native acceptance. If used,
declare the accepted projection policy explicitly; outside values stay unknown.
Do not borrow the same page's separate legacy WMI AppPoolState enum.
https://www.ibm.com/docs/en/tcamfma/6.3.0?topic=ar-attributes-in-each-attribute-group-8

DataDog's primary legacy IIS collector source independently names APP_POOL_WAS /
Current Application Pool State and Total Application Pool Recycles, classifying
the latter as a monotonic count. It corroborates names, not native numeric state
mapping or reset-proof continuity:
https://github.com/DataDog/integrations-core/blob/master/iis/datadog_checks/iis/iis.py

The current windows_exporter README no longer exposed the exact old metric string
found in an earlier search. Do not base an implementation on an unopened/stale
search snippet or assume a current exporter wire contract. No exporter/native/host
connection was made. Microsoft support docs name state/uptime counters but do not
resolve the recycle/state-code contract alone.

## Preferred direction to challenge before implementation

Further controller research on 2026-10-22, documentation only:

- The current windows_exporter source independently names both counters, uses the
  same seven state labels, and describes recycle count since WAS started. This
  corroborates the proposed provider contract; it is not Windows11.4/IIS deployment
  acceptance or proof of counter continuity:
  https://github.com/prometheus-community/windows_exporter/blob/main/internal/collector/iis/iis_app_pool_was.go
- Microsoft's reference source defines PERF_COUNTER_RAWCOUNT as DWORD + decimal
  point value without time averaging, yielding0x00010000. The two-counter adapter
  may accept ONLY this explicit policy and usable CStatus; a different actual
  provider type stays unsupported, never silently converted. The primary definition
  does not establish what type a particular IIS installation emits:
  https://github.com/microsoft/referencesource/blob/main/System/compmod/microsoft/win32/NativeMethods.cs
- Microsoft PdhGetRawCounterValue returns the actual counter type and requires
  checking CStatus even when ERROR_SUCCESS is returned; a missing instance is one
  documented example. Native FILETIME is local, so it must not become invented UTC:
  https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhgetrawcountervalue
  https://learn.microsoft.com/en-us/windows/win32/api/pdh/ns-pdh-pdh_raw_counter
- English counter addition is language-neutral but can succeed for an instance
  that does not exist. Admission alone is not an observation:
  https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhaddenglishcounterw
- An unindexed exact name selects the first same-named instance; #1 addresses the
  second. Rejecting # in operator input prevents arbitrary instance selection but
  by itself DOES NOT prove unique native association. Challenge the design on a
  bounded backend-built #1 ambiguity probe for each configured literal name,
  without wildcard enumeration; unknown probe results must withhold association.
  If rejected, state the alternative and the explicit provider uniqueness assumption:
  https://learn.microsoft.com/en-us/windows/win32/perfctrs/specifying-a-counter-path

Proposed implementation decisions still require internal design review. Do not
label these public-source findings a completed reader or native-host proof.

Use only two fixed English PDH counters for at most8 explicitly configured local
pool selectors, with opaque aliases and separate configured display labels; no
discovery, shell/AppCmd/PowerShell/WMI query, generic counter path, start/stop/recycle
operation or new external exporter connection. This reuses the existing lazy
System32 PDH/x64 ABI approach and avoids adding a command-execution surface just
to translate state. Verify expected native raw counter types from primary SDK/API
definitions before coding; do not infer type from a WMI mirror or third-party scan.

Keep raw pool names private and reject PDH wildcard/remote/index/duplicate-instance
ambiguity in configuration. Admit only fixed paths with usable CStatus and strict
bounded values. Treat each state's/count's failure separately; zero is observed
zero, not absence. Never infer native sample UTC, rate, increasing recycles, reset
time, uptime, full coverage, HTTP availability, health or cause from a point count.
Pool state is reported runtime evidence only; declared resource mapping is not a
verified Web Adaptor/application dependency. Exact target/native validation remains
pending. Synchronous PDH can block; existing single-read gate bounds workers, not
an interruptible native call. Preserve honest timeout/recovery language.

The existing PDH_RAW_COUNTER ctypes layout/ABI can be shared narrowly with disk
latency only if a real two-consumer extraction preserves old imports, behavior and
fake-native ABI/regression proof. Do not build a generic telemetry/framework executor
or rewrite verified disk logic. Resolve counter type/lifetime/association/closed
state contracts and exact edit/test manifest before the internal implementation
decision. No local source/fixture/native output was fabricated as acceptance.

## End-to-end acceptance scope still required

Optional disabled-by-default native reader and config, closed evidence models,
exact omission for older agents when disabled, current/final host grants/session/
config and existing payload limits; retained snapshots and selected-hour capture
parsers; small accessible live/saved UI with configured labels and neutral unknowns;
synthetic missing/denied/invalid/unsupported/zero/duplicate/type/ABI/privacy/retention/
late-session cases; focused new runner slice including existing native disk/agent/
host/history regressions, frontend types/lint/format/tests/build; documentation and
eventual independent review. Nothing in this list is marked implemented yet.
