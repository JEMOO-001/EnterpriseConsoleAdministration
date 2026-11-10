# Worker-owned deadline evidence

CODEX DIRECT, NO CLAUDE. Implemented and locally verified2026-10-24.
This prerequisite was found while designing the next private saved-job failure
rule. The rule itself is not implemented by this correction.

## Concrete source manifest

Changed:
- `backend/app/operations/worker.py`
- `backend/tests/test_job_deadline_evidence.py` (new synthetic regressions)
- `scripts/backend.py` (existing saved-health-alerts fixed slice only)
- this document, the next failure-rule design, continuation/roadmap/status and the
  security execution report.

Read only task-relevant project guidance/product sections, existing operation
records/job/trace/repository/runtime boundaries, `backend/app/health/collector.py`,
`backend/tests/operations_support.py` and `backend/tests/test_jobs.py`.
Protected `test_config.py` source, runtime artifacts and real environment data
were excluded. No schema, UI, dependency, account, host, live request or native action.

## Corrected behavior

The worker now retains its asyncio timeout context. It records TIMEOUT and its
own time-budget message only when that context actually expired. An unrelated
raw TimeoutError or a nested handler deadline reaches the existing internal job
failure path with fixed safe guidance. Neither proves the outer worker budget
expired. Native transport classification remains the handler's responsibility;
the existing collector NETWORK behavior is preserved.

The existing atomic worker-lease finish still records the same job and trace,
preserves completed steps, fails running steps using the terminal class and
skips unstarted steps. Heartbeats are cancelled and awaited; terminal failures
are not automatically retried. A failed job is separate from component health,
access, shared cause and native action certainty.

## Actual verification

The approved fixed slice was extended by this new synthetic test file and
worker lint/format scope. No existing test source/assertion was changed.

- Formatter1840e6: one new test file formatted,33 unchanged.
- Before production edits, checke66560 TERMINAL1: **3 failed in2.10s**. All three
  queued actual-worker cases returned the false30-second budget message instead
  of fixed internal failure guidance: before any steps, after completed/running/
  pending progress, and a separately expired inner timeout. The runner stops at
  maxfail3, so later class/privacy/drain assertions and the genuine-expiry control
  were not executed on that old production tree.
- Minimal production guard saved; formatter4c0b50 TERMINAL0,34 unchanged.
- FINAL owned79469, initial21be34/finalbd4510 TERMINAL0:
  **208 backend tests passed in111.07s**, Ruff/format34files clear.
  The four new final-green cases inspect actual persisted job/trace classes,
  safe public messages, preserved finished steps and failed/skipped progression,
  owner isolation, cleared worker lease, no automatic retry/native calls and
  drained tasks. A real0.2-second outer timeout still records TIMEOUT and drains
  the handler. Existing native NETWORK, observed Down versus failed Unknown,
  cancellation/shutdown/recovery/lease/storage/alert/auth assertions all pass.

Full production/runner/new-test diffs were self-reviewed. Earlier204alert tests
and the current208slice overlap; never add these totals. At that worker-only checkpoint frontend source was
unchanged: prior387/1871.5943ms and lint/format/types/build remain retained, with
main497.04kB/lazyAlerts69.76kB/reverse28.79kB and no warning. Settled frontend and
491reference/89.22s gates were not rerun. The subsequent completed failure-evidence
reader and its newer combined proof are in alerts-job-failure-evidence.md.

Self-review is not independent acceptance. Independent, mounted/native,
consolidated, full-product and deployment acceptance remain pending.

## Remaining work

The next concrete design is `alerts-job-failure-plan.md`. First implement a
bounded private saved-failure evidence review using actual owned job/trace records.
The later notice transition still needs explicit preview/confirmation/apply/
recheck, atomic dedupe/audit/recovery, separately scoped maintenance and capacity
proof. No native/bulk administration job support is inferred from the product's
example alert rule. Other alert sources/scheduling/adapters and broader roadmap
work remain unfinished.
