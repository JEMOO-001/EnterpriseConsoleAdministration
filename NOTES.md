# NOTES / CHANGELOG (branch `jean`)

Log every problem, the safe choice made, and what the maintainer could do differently.

## 2026-11-29
- Docs written: `docs/UI-KIT.md`, `docs/BUILD-PLAN.md`, mockups in `docs/design/`.
- Problem: the build environment had no way to create a branch or commit to GitHub. Needed a token from the maintainer (fine-grained, this repo only, Contents read/write). Safe choice: finished the docs and designs offline, waited for the token. Alternative for the maintainer: commit the docs himself from the files.
- Testing: sample data only. No real Portal available from the build environment.

## Phase 1 (shell + kit)
- Added JeanLayout (top bar, 8 tabs), kit styles, People (read-only), placeholder pages for Servers, Logs, Problems history, Settings tabs.
- Tested: tsc, lint, build pass. npm test: 12 failures exist on the untouched muse baseline too (same 12, account/401 tests); not caused by this work.
- Visual check: layout renders; pages show "Connection unavailable" because no backend/Portal here. Real data not tested.
