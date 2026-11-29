# Easy Console UI kit and design spec ("Calm Home")

Status: design agreed by the maintainer on 2026-11-29. Mockups only. No app code changed yet.
Branch: `jean` (from `muse`). Images: `docs/design/`.

## 1. What this is
The Console is a **control layer** on top of Portal for ArcGIS Enterprise. The truth always lives in Portal and ArcGIS Server. The Console reads from them, shows the result in plain words, and (when switched on) makes changes through them. It keeps only its own records: previews, activity, saved checks, timings, and its own settings.

Goals, in the maintainer's order of importance:
1. Easy and pleasant. Not a "newspaper full of data". One screen per page. Things are added one by one.
2. Looks never override usability or performance.
3. Portable: works with any company's Portal. Nothing company-specific in the code.
4. Free first: no paid service is required.

## 2. Look and feel (concept C, "Calm Home")
- Warm light background, large type, soft colored cards (peach, mint, lavender, sand), white cards for lists.
- System font stack only (no web fonts, fast). Finer headings, soft shadow instead of heavy borders.
- Color means one thing: green = fine / can see, amber = soon / slow, red = broken / cannot see, orange = the main action and "where it goes".
- Never color alone: every status also has a word.
- No decorative animation. Short motion only, and respect "reduce motion".
- One orange button always top right: **Investigate a report**.
- Round sub-tab buttons under the page title switch parts of the same tab.
- Lists show the first 6 to 8 rows and page ("Next"), so there is no long scrolling.
- Writes show a small amber tag: "Changes Portal, preview + confirm".
- Resources the maintainer shared (jiro.build, header.design, recent.design, landdding.com, fontinlogo.com) are marketing-site galleries. Only the spacing/type/shadow ideas were used. No templates or prompts were copied.

## 3. Rules that apply everywhere
1. **Popups, not page jumps.** Any action (share, add user, create group, move data source, switch gateway, configure a source) opens a popup in the middle of the screen or a side panel, then closes back to the exact same place. the maintainer loses his place when pages change.
2. **Preview, then confirm.** Every change to Portal shows Before / After and needs a confirm tick. Nothing is sent before that. Writes are **off by default** and enabled in Settings.
3. **Reading never changes anything.** Checks, the graph, the assistant: read only.
4. **Honest about gaps.** If a value is not reported by the server it says "not reported". If a graph hit its limit it says "may be incomplete".
5. **Not set up yet is a page, not an error.** See section 6.
6. **No secrets stored in code or shown on screen.** Passwords/tokens live on the server only and are never read back to the UI.
7. Every clickable thing is labeled with where it goes (see `docs/design/navmap.png`).

## 4. Navigation: 8 tabs and their pages
Top bar: `Home · Items · Problems · Sharing · People · Servers · Logs · Monitoring`, orange **Investigate a report**, and a **J** menu (Settings, Sign out).

| Tab | Sub-tabs / pages | Answers |
|---|---|---|
| Home | Is Portal OK? | Anything need me today? |
| Items | All items; Item: Overview, Connections (List / Graph), Who can open it | What is this item, what does it need, who can open it |
| Problems | Now, History | What is wrong and what do I do |
| Sharing | Who sees what, Change sharing | Who can see how much; change it safely |
| People | Users, Groups, Roles (+ New user, New group, bulk actions) | Manage people like Sharing |
| Servers | Overview, Services, Data stores, Machines, Gateways, Certificates, Platform | What runs where, on which machine, from which data |
| Logs | Portal & Server logs, Console activity | What happened |
| Monitoring | Live, Slowest steps, Usage history, Check history | How healthy, is it getting worse |
| Settings (J menu) | You, Connections, Session, Assistant | Connect and configure |

Monitoring and Problems stay **separate** (the maintainer's decision). Each problem has a **See trend** side panel link into Monitoring. If 8 tabs feels like too many later, Monitoring can become a "Trends" sub-tab of Problems.

Screens are in these sheets (each sheet has 4 screens):
- `sheet-1-start.png`: Sign in, First run (Portal), First run (sign in + optional sources), Home
- `sheet-2-items.png`: Items, Item Overview, Connections List, Connections Graph
- `sheet-3-items-problems.png`: Who can open it, Problems Now, Problems History, See trend panel
- `sheet-4-sharing-people.png`: Sharing Who sees what, Change sharing, People Users, New group
- `sheet-5-people-servers.png`: Groups, Roles, Servers Overview, Services
- `sheet-6-servers.png`: Data stores, Machines, Gateways, Certificates
- `sheet-7-platform-logs-monitoring.png`: Platform, Logs, Console activity, Monitoring Live
- `sheet-8-monitoring-settings.png`: Slowest steps, Usage history, Check history, Settings You
- `sheet-9-settings-popups.png`: Connections (required/optional), Session, Needs configuration, Share popup
- `sheet-10-phase2.png`: Assistant answers, Assistant Share popup, Assistant options, Person/Group picker

## 4b. Key designs
### Connections (inside an item)
Per item. First asks "Check for whom?": toggle **Person | Group**, then a filtered list (people: name, username, role, groups; groups: size, owner). Result card: "Sara can see 3 of 5", two lists, Can see and Cannot see. A red row has **Share...** which opens the Share popup (Before / After, confirm tick) and returns to the same place with the row moved to Can see. Outside layers (ArcGIS Online, another server) show as cannot see with no Share button, because they belong to someone else.
A **List | Graph** toggle sits in the same tab. Graph: compact left to right, "uses this item" on the left, the item in the middle, "this item uses" on the right. Green/red/orange chips. One screen, no scroll. Click a red chip to open the same Share popup.
Sharing rule (the maintainer): an item and what it uses must be visible to the same audience. Share together with the dependencies, and unshare together (only items used by nothing else, so another app is not broken).

### Sharing and People
Both follow the same 3 steps: choose, choose, preview and confirm. People supports select several users and bulk actions (Add to group, Change role, Disable), New user, and New group (name, members, preview). Every change is saved to Console activity (who, what, before, after).

### Servers
- Services: from the server, each with machine and **data source**.
- Machines: IP, CPU, memory, disk bars (from the Windows collector), services on each, heaviest first. ArcGIS does not report CPU per service, so per service we show requests, response time, instances.
- Data stores: move picked items to another database / dataset / feature class. Needs a same-fields check, saves the old source, preview + confirm. The riskiest write.
- Gateways: declared gateway names: DNS, port, certificate, where it routes. Shows which items are reached by gateway name vs straight to a machine name, with a button to switch picked items to the gateway name (preview + confirm).
- Lists are discovered live (a machine added or removed just shows up or turns "gone").

### Monitoring
KPI tiles, bars instead of line charts, busiest services, a 24 h check strip. Slowest steps shows now vs normal and says what we can and cannot say about the cause.

### Setup and configuration (portable, no .env)
- Settings are stored in the Console's own store from the first setup. **No .env file.**
- A global `configured` flag starts at 0. The only required value is the **Portal URL**. Saving and testing it sets configured = 1. Until then only the Setup wizard is shown.
- Everything else is optional, each with its own flag: Server admin, Windows machines, Gateways, Database metrics.
- A page for an unset optional part shows "needs configuration" and a **Configure** button (opens a side panel).
- Secrets are saved on the server, write-only, never shown again.
- Wizard: Portal, Sign in, Server, Windows machines, Gateways, Finish. One step at a time, each with a Test button.

### Session
Stay signed in while the browser is open (across tabs); sign in again only after the browser is really closed. Server holds the Portal token. If Portal expires the token, one sign-in is needed. Changes still need the confirm tick, never a password. Tradeoff: a longer session plus write power. Writes stay off by default.

### Assistant (phase 2)
Ask box in the top bar, Arabic or English. "Sara can't open Field Survey App" runs the same Connections check and answers with the same result card and a Share button (same popup). Free option first: phrase matching to the existing checks. Optional free-tier LLM, off by default, only turns a sentence into a known check, no item data sent. Asking never changes anything.

## 5. Where each feature really comes from
See `docs/design/feature-sources.png`. Short version: reading comes from Portal REST and ArcGIS Server Admin; machine CPU/memory from a Windows/IIS collector with separate credentials; slow steps, Console activity, saved checks and setup flags are the Console's own records. Writes are Portal sharing / community / item operations and Server admin edits.

## 6. Real vs inferred (read this before building)
- All images are **mockups with sample data** (Parcels 2024, Sara, machine01...). No running app was seen.
- muse's real code was read for: routes, sidebar, Sharing 3-step flow, group search, dependency reading, access check API. Not read: item-details sub-components, SettingsPage, SignInPage.
- Not verified against any real Portal: the Portal/Server API operations for People writes, data source moves and gateway URL switches, and admin permissions for them. Each needs a check before it is built.
- the maintainer's Portal is on his work network, so no real-data testing is possible from the build environment. Anything built will be tested with sample data only.
