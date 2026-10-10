# Browse and investigate visible Portal data

## Named-user default and resumed roadmap — 2026-10-10

Access Investigation now defaults to the verified signed-in username. Selecting
another user keeps that subject when choosing another item; leaving the advanced
username input blank preserves the selection. An unverified or expired account
cannot trigger an implicit anonymous investigation. Public-audience checks require
**Advanced: check the public audience**. Conflicting or duplicate audience
parameters are refused locally before a request.

The report compares observed sharing and reported memberships for the selected
user. It does not impersonate that user or prove their feature-service operations.
Unknown evidence remains unknown. Group sharing still needs the supported
choose-group/preview/apply/recheck administration workflow at roadmap step 10.
No live sharing or membership change was performed.

Verification: 66 frontend tests passed, including eight audience/API cancellation
regressions; lint, formatting, TypeScript and production build passed. Independent
local source review found no actionable issues. These totals include separately
unaccepted logging-settings work in the current tree. Mounted keyboard/responsive
and live Portal checks remain pending. The newest human continue instruction
resumes the full roadmap and scheduled follow-up; older hold notes are historical.

## Opening browse correction and simpler controls — 2026-10-10

This correction supersedes the control labels and verification totals below.
The user's live screenshot showed an empty opening Content page despite visible
items appearing after Apply filters. The previous blank request used a bare `*`;
the tests had treated that as a successful browse without establishing native
Portal compatibility. Default browsing now sends the fixed inclusive creation
range `created:[0 TO 4102444800000]` (1970 through 2100-01-01 UTC). Actual search
and owner/type/sharing filters keep their native clauses without a wildcard
prefix. The range is a bounded indexed view of items visible to the investigating
identity, not a guaranteed complete organization inventory. See the
[native search reference](https://developers.arcgis.com/rest/users-groups-and-items/search-reference/).

Opening Content requests its first page automatically. The main bar has Search;
optional owner/type/sharing controls live under Filters. Choosing a type or
sharing option applies it immediately, and Show all resets both the applied
selection and an unsubmitted draft. Users and Groups use the same simple Search
and Show all flow with optional Sort. Forms stay mounted during selection changes
so native controls retain focus; Back/Forward synchronizes drafts and clears old
lookup validation errors. Cards show name, type, owner and sharing first. Check
access is the main investigation link; More contains details, dependencies,
modification/tags and Open in Portal.

Access Investigation now leads with the selected user/item and short findings.
Private sharing says **Private item—review access**; an unmatched visible group
says **Group access not confirmed**. Neither is presented as denied effective
access. The presentation uses optional structured item sharing/type metadata,
never parsed evidence prose. Full paths, evidence, next steps, memberships and
limitations remain available in disclosures. Review item and User & groups are
inspection links. No Portal sharing, account or membership mutation was added.

The content-browse backend gate passed **187 tests in 26.24 seconds**, including
actual production API composition where the old wildcard returns no rows and the
opening browse returns visible rows, authentication/account switching, paging,
native filter forwarding, metadata absence and fixture behavior. Ruff and
seven-file formatting passed. Root reviewed the backend; a separate local agent
reviewed the frontend and identified the resolved focus/error-reset corrections.
The final frontend run passed **57 tests**, lint, formatting, TypeScript and Vite
build (2116 modules, main JS 454.22 kB / 123.31 kB gzip). The tests do not mount
the forms. The frontend checks
include separately parked logging-settings source; this checkpoint excludes its
production changes and does not accept that unfinished workflow.

Mounted keyboard/responsive acceptance and native authenticated Portal
compatibility remain pending. Restart the existing backend once using RUN-DEV.md
and refresh the browser before checking this behavior: the development backend
does not reload changed Python code automatically. No live Portal request,
mutation, credential transfer or host configuration change occurred. That increment was completed during the earlier hold; the newer continue
instruction above resumes the roadmap and follow-up.

The selected earlier-section enhancement on 2026-10-10 makes Users, Groups and
Content & Apps open with cards and a first page of visible data. No search term or
known ID is needed. Filters narrow the list; the table view remains available.
The existing account visibility limits still apply. An empty page is not proof
that the organization has no users, groups or items.

## Browse controls

- Users: username, full name or creation-time sorting, ascending or descending;
  reported role, account state, profile visibility and last sign-in on each card.
  Expand **Inspect reported privileges** to fetch that account's reported codes.
  Open **Account & memberships** or **Investigate access** for the next inspection.
- Groups: title, owner, creation-time or modification-time sorting; visible
  metadata and a link to the separate paged member inspection.
- Content & Apps: Search and optional owner, item type and sharing filters; cards
  show item type, owner and sharing, with Check access and additional actions
  under More.
- Access Investigation: browse the audience accounts and choose an application,
  map or layer by name. The selected username and item ID are filled automatically.
  Dependencies uses the same item chooser. Known-ID lookup remains an advanced
  option.

Pages request at most 20 records. User/group sorting is forwarded to the fixed
Portal directory request on every page, rather than sorting only the current
page in the browser. Blank queries load automatically. Search, selection changes
and Show all start at the first page; Show all also resets an unsubmitted draft.
Privilege details are fetched only when expanded, not for every listed account.

This is the reusable browse pattern for investigative lists: visible metadata,
bounded paging, filters and actual supported actions. It does not automatically
run an expensive Enterprise inventory inspection or expand the source trust list.

## Check a user's feature access

1. Sign in to the Console with the investigating operator's Portal account.
2. Open **Access Investigation**, choose the intended user, and select the app or
   feature layer from the cards.
3. Follow the visible dependency chain. Inspect sharing, matching memberships and
   missing evidence at the app, map and layer; a shared app does not establish
   access to every referenced resource.
4. State which operation the user needs: view/query, add, update, delete or export.
   Confirm that operation in the user's own session, with the relevant layer
   capabilities and editing restrictions. The current report does not perform
   those user-session operation tests or impersonate the selected username.

Reported privilege codes are account evidence. A sharing prerequisite match is
not a guarantee of effective feature-service access. Hidden resources, omitted
memberships, service settings, account state and network failures can leave the
answer incomplete.

For a restricted audience, ArcGIS normally shares an item with a suitable group
whose members include the intended user. Editing is a separate configuration and
privilege question. See the [ArcGIS Enterprise 11.4 sharing guide](https://enterprise.arcgis.com/en/portal/11.4/use/share-items.htm).

## Can the Console fix sharing?

The current Console is read only for Portal users, groups and item sharing.
Cards expose available inspection controls; there is no functional add/delete/
update-user or share-item action yet. Roadmap step 10 still owes those supported
administration workflows. A future sharing correction must preview the affected
items/audience, verify the operator's authority, apply the supported Portal API
change, record it and recheck dependencies. A successful change to one item would
not by itself prove that the whole application works for the user.

## Verification and limits

The directory-browse backend slice passed **152 tests in 37.54 seconds**, with
Ruff and five-file formatting clear. It covers native sort forwarding across
pages, all supported sort/order combinations, default behavior, literal searches,
invalid/repeated selectors, authenticated admission and refusal before contact.
Root reviewed the backend change; a separate local agent reviewed the frontend
and cleared the form-reset correction.

The final frontend run passed **53 tests** (746.2366 ms), lint on 179 files,
formatting, TypeScript and the Vite build. Four added tests exercise actual blank
API reads, fixed parameter forwarding, encoded audience links and cancellation/
purge of a pending private profile read. The build emits lazy user/group cards
and has no large-chunk warning; main JS is 449.71 kB (122.16 kB gzip).
These tests do not mount the form or establish visual/keyboard acceptance.
The frontend run covers the current working tree, including the separately parked
logging-settings source; it does not accept that unfinished workflow. The browsing
checkpoint excludes its production changes.

Mounted, responsive and live authenticated verification remain pending. The
browser inventory had no open tabs, and the prior local preview attempt was
blocked by its access rules. The user was asked to open the synthetic preview.
No live Portal change or credential transfer occurred. The newer continue instruction above supersedes the earlier hold. Logging-
settings work remains separate and is not accepted by the browsing checkpoint.
