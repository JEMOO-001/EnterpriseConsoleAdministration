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

## Round 2 (checked against the built-in synthetic Portal)
- Ran the repo's own fixture backend (backend/tests/ui_fixture.py, fake data) plus the frontend, signed in as fixture-owner, took screenshots of every tab. Sample data only.
- Changed to match the agreed design: Home (greeting, Action needed / Portal / Content cards, recent activity), Items (card grid, filter chips, Open + Who can open it?, 8 per view), Item page with 3 tabs (Overview, Connections, Who can open it), Connections now has Can see / Cannot see columns and "X can see N of M".
- Added the older style sheets (monitoring, inventory, content, directory, operations) so reused Logs/Monitoring pages are styled.
- Known gaps vs the design sheets: (fixed in round 3: item Overview is now the 3 colored cards; the older detailed page is at /items/<id>/technical, linked from Overview); Servers Overview/Services/others still use older inner look; Services/Gateways/Certificates/Session still placeholders; Monitoring sub-tabs (Live, Slowest, Usage, Check history) not split; Setup wizard (6 steps) not built, only the Portal address card; Connections graph is one-sided (uses), not "used by | item | uses".
- Sign-in rate limit (5 per 15 min) can make tests look broken; restart the fixture backend to reset.

## Round 3
- Restored the old console.css (as styles/legacy-console.css) so reused Servers/Logs/Monitoring pages are styled; this fixed words running together ("Last check11/30/2026") that I saw in my own screenshots.
- Items: view number jump and a hint when there are many items (10,000 case). Not tested with 10,000 items, only the 8-item fixture; server pages are 20 per read, 8 shown per view.
- People: on his real Portal the Users list showed "first 20 of 0". The code asks Portal for community/users with q=* (muse code, unchanged). Cannot test from here. Added an honest message and kept search. Alternative: ask the maintainer to type a name; if search works, the empty list is a Portal listing limit, not a bug.

## People (round 4)
- Users list: if Portal returns nothing for a blank search, the backend retries with the organization member list (portals/self/users, read only). Needs a test on the real Portal; directory backend tests (167) pass. Paging 20 per page, search kept.
- People matches the agreed sheet: tabs with counts, checkbox list with bulk bar, detail card (member of, Can they open an item, Add to group, Change role, Reset password, Disable, Delete), + New user / + New group.
- Every change opens Before/After + confirm tick. The Apply button is DISABLED: no Portal write for users/groups is wired because those Portal calls cannot be verified from here. Safest choice; alternative: wire them after one test on his real Portal with a test user.
- New group: members come from the ticked users in the list.

## People round 5 (real Portal calls, preview + confirm, off by default)
- Implemented per Esri docs: createUser (portaladmin), updateUserRole, addUsers (max 25/request), community update (password), disable/enable, item/group reassign, delete. Add members from CSV (header Email, Role, User Type, First Name, Last Name, Username, Password; max 200 rows).
- All writes: preview (Before/After) then confirm tick; apply needs the admin switch ON (file `.runtime/people-writes.json`, off by default, turned on from the People page, loopback only).
- Tested only against the synthetic fixture and a fake client. NOT tested on a real Portal.
- Problem: Esri documents no one-call "reset password". Did: Update User with a typed new password (arcgis provider). Alternative: let Portal send the reset email.
- Problem: role/user-type compatibility matrix is an approximation (viewer type -> Viewer only; Creator/Professional -> all). Portal does the final check and its refusal is shown.
- CSV: Role and User Type swapped columns are auto-detected with a warning (Creator is a user type; Data Editor is a role). Passwords need 8+ chars with a letter and a digit.
- Delete: checks ownership first (capped at 1000 items); items/groups are moved to the chosen user first; if any move fails the account is NOT deleted.
- No Console audit record is kept for these writes yet.

## People round 6 (the maintainer's real-Portal test of round 5)
- Problem: Change role showed Data Editor in the Console but Portal's Members page still showed Viewer/Viewer (user type Viewer only fits the Viewer role). Cause not provable from here (no Portal access): either Portal accepted the call without applying it, or the single-user record and the Members list disagree.
- Did: every role/type/disable/enable change is now re-read from Portal (the organization Members list first, the single-user record as fallback). Success is shown only when the re-read matches; otherwise "not applied" with what Portal reports.
- Change role only offers roles that fit the person's current user type, and the preview refuses a role that does not fit. New Change user type action (portals/self/updateUserLicenseType). This endpoint is NOT in Esri's public REST reference (confirmed by an Esri community thread and the Esri support article that uses it from the Portal Directory); it is what Portal's own Licenses page uses. Parameters used: users, userLicenseType. Untested on a real Portal.
- Card: name as title, role under it, everything else under "Details". List rows no longer print "role not reported" (the search list does not carry the role).
- Disable/Enable badge: the Portal search list can lag, so the badge uses the fresh re-read.
- Alternative: if updateUserLicenseType fails, change the user type in Portal's Members page, then use Change role here.

## People round 7: one "Change role / type" dialog
- Pick user type, then a role that fits it. Preview shows "Viewer / Viewer -> Creator / Data Editor". Applies type first, then role, and re-reads from Portal after each step. If step 1 fails or Portal still reports the old type, the role is not attempted and the message says which step failed.
- The separate "Change user type" button is removed from the card (the op still exists in the API).

## People round 8: Groups
- Listing: a blank group search that comes back empty now tries the organization-wide query (orgid:<id>, read from portals/self) and then falls back to the signed-in user's own groups. Cause on the maintainer's Portal not confirmed from here.
- Group page (click a group): owner, people with Owner / Group manager / Member tags, Details expander. Actions: Add people (searchable picker), Edit group (title, description, summary, tags, access, invitation only, view only), Change owner (reassign), Delete group, Remove people and Change access (member / group manager) for ticked people, + New group.
- Esri endpoints: community/createGroup, groups/<id>/update, removeUsers (max 25), updateUsers (admins=... promotes, users=... demotes; from Esri's arcgis-rest-js, not in the REST reference pages), reassign, delete. Reads: community/groups/<id> and userList.
- Every change is re-read from Portal. Success shows only if the re-read matches (title/access, owner, members, role in group, group gone).
- Owner cannot be removed; protected groups cannot be deleted from here. Real Portal untested; synthetic fixture only.

## People round 9: Roles
- Roles tab: every role from portals/self/roles with Built-in / Custom tag. Click one: name, description, privileges, people who hold it (found by scanning the Members list, capped at 4000 people). Built-in roles are read-only.
- Custom roles: + New role (name up to 128, description up to 250, privilege checklist with search), Edit role, Delete role (refused while anyone still has it).
- Esri endpoints: portals/self/createRole, roles/<id>/update, roles/<id>/setPrivileges (privileges={"privileges":[...]}), roles/<id>/delete. "self" is used as the portal id, as for updateUserRole.
- The privilege checklist is the built-in Administrator role's privilege list as this Portal reports it (so it matches 11.4), with Esri's wording from the setPrivileges reference page. If Portal does not report it, the list falls back to the names in Esri's page, which includes some privileges that only exist in newer versions.
- Every change is re-read from Portal; success shows only when name, description and privileges match.
- Real Portal untested; synthetic fixture and fake client only.
