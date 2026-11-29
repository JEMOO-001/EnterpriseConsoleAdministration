# Build plan (branch `jean`)

Rules: work only on `jean`. Never touch `main` or `muse`, no merges, no force pushes. Writes to Portal default off, always preview + confirm. Free tools only. No secrets in code or logs. Log every problem and decision in `NOTES.md`.

## What exists in muse vs what is new
| Area | muse today | New work |
|---|---|---|
| Layout, tabs | Easy layout, 6 sidebar items, Investigate button | Top bar with 8 tabs, sub-tabs, J menu |
| Home, Items, Item | Built (Home, Items, Item page) | Restyle, Connections and Who can open it tabs |
| Problems | Built (Now) | History tab, See trend side panel |
| Sharing | Built, real 3-step change flow with confirm | Popup version, share with dependencies, Who sees what |
| Investigate | Built (current user only) | Person/Group picker, merged with Connections |
| Dependencies | API + sharing check exist (contentApi.dependencies, dependencySharingApi) | Connections List and Graph UI |
| Group search | Built (fetchAllGroups) | Person picker (directoryApi.users exists, no picker) |
| People | Old pages exist, not routed | Users/Groups/Roles routed and restyled, writes |
| Servers | Old pages exist (Hosts, Databases), not routed | Overview, Services, Machines, Data stores, Gateways, Certificates, Platform |
| Logs | Old pages exist, not routed | Logs and Console activity |
| Monitoring | Built (Monitoring) | KPI/bars restyle, Slowest steps, Usage, Check history |
| Setup / config | Env/.env based (CONSOLE_*), defaults are company-specific | Settings store, configured flags, wizard, no .env |
| Session | 15 min idle / 1 h cap | Stay signed in while browser open |
| Assistant | none | Phase 2 |

## Phases
0. **Docs** (this): UI kit, plan, mockups, notes. Done when committed to `jean`.
1. **Foundation**: design tokens (colors, type, spacing), shared components (card, tag, row, popup, side panel, toggle), top bar with 8 tabs, routing for all pages, empty/"needs configuration" component. Sample-data mode for testing.
2. **Settings store and Setup wizard**: settings table (no .env), configured flags, Portal URL test, optional sources, secrets server-side write-only.
3. **Read pages**: Home, Items, Item (Overview, Who can open it), Problems (Now, History), Logs, Monitoring (restyled).
4. **Connections**: person/group picker, List view, Graph view (plain SVG, no library), Share popup (reuse muse share flow).
5. **Sharing and People**: Who sees what, popup sharing, share with dependencies, Users/Groups/Roles read, then writes behind flag.
6. **Servers**: discovery, Services, Machines, Gateways, Certificates, Platform, Data stores read.
7. **Risky writes** (off by default): data source move, gateway URL switch.
8. **Session** change.
9. **Assistant** (phase 2): phrase matching, then optional free LLM.

## Risky parts
- Writes: People changes, data source move and gateway switch are unverified against real APIs. Data source move needs schema match, saved old source, test.
- Session: long-lived session plus write power. Keep writes off by default, confirm tick per change.
- Dynamic discovery needs read permissions the account may not have. Fall back to "needs configuration".
- Dependency graph is capped in the backend (depth and nodes) and only covers common item-data references. Show "may be incomplete".
- Per-service CPU is not available from ArcGIS.
- No real Portal available to the build environment: sample-data tests only.
