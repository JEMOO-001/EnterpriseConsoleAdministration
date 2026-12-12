# AGENTS.md

Operating notes for this repo. Keep it short and current; a stale note here is
worse than no note.

## Naming convention (persistence / models / services)

- `*_models.py` = Pydantic/DTO contracts (request, response, stored record).
- `*_store.py` = SQL repository (one class, one table family, no business rules).
- `*_service.py` = business logic (policy, evidence, orchestration).
- The bare `models.py` / `service.py` / `storage.py` files inside `monitoring/`
  and `alerts/` are legacy package-level aggregates, not new modules: do not
  add a new bare file; add a named `*_models.py` / `*_store.py` / `*_service.py`
  module instead.

## Function size

- Soft limit: ~80 lines for a new function. A longer function must be split
  into named phases as private methods (`_validate_claim`, `_insert_claim`,
  …) so the public method reads as a short sequence of calls. Do not do
  big-bang refactors of existing long functions; split them when they are
  next touched.

## Failure reporting

Give operators a visible, actionable reason for failed or unverified actions.
Log handled operational failures with a safe code and a request reference when
available. Preserve partial results with an explicit warning. Keep credentials,
request bodies, and raw upstream errors out of browser messages and logs.

## Tests

- Run slices with `python scripts/backend.py check --slice <name>` from the
  project root (it uses the project's `.runtime` basetemp). Do not run pytest
  with `--basetemp` under `/tmp`: it has filled up before.
- Never run two pytest processes at once in one VM: they collide creating
  `.runtime/pytest`.
- The console test fixture needs `NO_PROXY=localhost,127.0.0.1` (bracketed IPv6
  entries in `NO_PROXY` make httpx raise `InvalidURL`).
- Known environmental failures in this VM (not regressions): Oracle driver
  absent, sandbox-proxy IPv6 failures, the IIS log-centre timing flake
  (`test_iis_unsupported_or_future_input_fails_before_configuration_and_agent_contact`).
