# Contributing

Thanks for looking. This page covers how the code is laid out, how to run the
checks, and the conventions a change is expected to follow.

## Set up

The backend needs Python 3.12 or newer, the frontend Node.js 22.12+ or 24+. See
the quick start in [README.md](README.md) and [RUN-DEV.md](RUN-DEV.md) for the
full setup.

```bash
cd frontend && npm ci
```

## Run the checks

From the project root:

```bash
python scripts/backend.py check --slice <name>   # backend lint, types and tests
python scripts/typecheck.py                      # mypy: fails on new type problems
python scripts/test_shard.py 1 4               # one quarter of the backend tests (CI runs all four)
python scripts/backend.py probe                  # two real read-only GET requests
python scripts/backend.py content                # one real search, allowlisted summary only
```

From `frontend/`:

```bash
npm run lint
npm test
npm run format:check
npm run build
```

A change is expected to keep `npm test` and `npm run build` green and to leave
`npm run lint` and `npm run format:check` clean.

## Backend layout

- `*_models.py` - Pydantic/DTO contracts (request, response, stored record).
- `*_store.py` - SQL repository: one class, one table family, no business rules.
- `*_service.py` - business logic: policy, evidence, orchestration.

The bare `models.py` / `service.py` / `storage.py` files inside `monitoring/` and
`alerts/` are legacy package-level aggregates, not new modules. Do not add a new
bare file; add a named `*_models.py` / `*_store.py` / `*_service.py` module
instead.

## Function size

Soft limit: about 80 lines for a new function. A longer function should be split
into named phases as private methods (`_validate_claim`, `_insert_claim`, ...) so
the public method reads as a short sequence of calls. Do not start a big-bang
refactor of an existing long function; split it the next time it is touched.

## Failure reporting

Give operators a visible, actionable reason for a failed or unverified action.
Log handled operational failures with a safe code and a request reference when
one is available. Preserve partial results with an explicit warning. Keep
credentials, request bodies and raw upstream errors out of browser messages and
logs.

## Tests

- Add a test for a new refusal, a new limit or a new write path. A test that only
  walks the happy path is not enough for anything that writes.
- Use the synthetic fixtures already in the suites (`backend/tests/operations_support.py`,
  `frontend/tests/`). Never point a test at a real deployment.
- Test plumbing that bites in this repository:
  - Run backend slices with `python scripts/backend.py check --slice <name>` from
    the project root; it uses the project's `.runtime` basetemp. Do not run pytest
    with `--basetemp` under `/tmp`.
  - Do not run two pytest processes at once on one machine: they collide creating
    `.runtime/pytest`.
  - The console fixture needs `NO_PROXY=localhost,127.0.0.1`. Bracketed IPv6
    entries in `NO_PROXY` make httpx raise `InvalidURL`.

## Commits and pull requests

- One change per commit, subject in the imperative mood ("Fix ...", not "Fixed ...").
- Say what changed and why in the body; link the issue when there is one.
- Never commit credentials, tokens, a real Portal address or customer data, not
  in code, not in a fixture, not in a log sample. Use the synthetic values the
  suites already use (`https://portal.example.com/portal`, `.test` hosts).
