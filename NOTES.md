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

## Phase 2 (setup store, no .env)
- Backend: app/core/app_settings_file.py (JSON in .runtime/app-settings.json, only portal_url, no secrets) is a settings source below env/.env and above defaults. New API: GET /api/setup/status, PUT /api/setup (same-origin check, loopback clients only). Frontend: Settings > Connections shows the Portal address card.
- NOT tested at runtime: the sandbox has Python 3.10 and the backend needs 3.12 with pinned packages that cannot be installed here. Only py_compile and frontend typecheck/build ran. Please run the backend tests once on your machine (`pytest backend/tests`).
- Problem/choice: only the Portal URL is stored in the app store; other lists (inventory targets, collectors, tokens) stay env-based for now because they carry secrets and need a safe write-only design. Alternative: extend the store later, phase by phase.
- Change takes effect after a Console restart (settings are read at startup). Alternative: live reload.

## Phase 4 (Connections)
- Sharing now has two sub-tabs: Connections (new) and Share (the inherited muse 3-step flow with Before/After + confirm).
- Connections: pick Person or Group, pick an item, see List or Graph (plain SVG, depth columns, colour plus word). Person uses the existing access report (sharing settings only; real access is not tested, and the page says so). Group shows whether the item's groups include it. "Share..." opens the muse share flow inside a popup, so the page behind does not change.
- Tested with sample data only: graph rendered from made-up nodes (screenshot checked). Network pages not run against a Portal.
- Limit: Portal exposes no "everything this person can reach" query, so Connections is per item. Alternative: a background scan of items (slow on a big Portal), not built.
- Group mode list shows each dependency's own sharing level, not group-specific access, because no per-group access read exists.

## Phase 3/6 (Problems, Logs, Servers)
- Problems: Now (inherited list) + History (incident records) + "See trend" side panel (incidents opened per day, last 14 days, from this Console's own records, not a Portal metric).
- Logs: Portal & Server logs reuses the existing monitoring log page; Console activity reuses the operation traces page. Servers: Overview (health), Machines (host), Data stores (database), Platform (performance) reuse existing pages inside the new shell. Services, Gateways, Certificates are still "planned" placeholders.
- These reused pages keep their older inner look; only the shell and sub-tabs are new. Not tested against a real Portal.
- Alternative: restyle each inner page one by one (more work, no new data).

## Phase 9 (assistant), and what was NOT built
- Settings > Assistant: free phrase-matching helper (offline, only points to a page, changes nothing). The optional free-LLM option is not built; it stays off. Alternative: wire a local model later.
- NOT built, on purpose: People writes (create/disable user, group edits), data-source move, gateway switch, session-length change. Reason: the exact Portal/Server write operations are unverified from here (no Portal access), and a blind write to a production Portal is unsafe. Safest choice: leave read-only. If you want them, tell me which operation and I build it behind preview + confirm, default off.
- Still placeholders: Servers > Services, Gateways, Certificates; Settings > Session.
- Everything here was checked with typecheck, lint, build and sample data only. Please run backend tests and try with your real Portal before trusting it.
