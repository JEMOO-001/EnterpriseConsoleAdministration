# Browse and investigate visible Portal data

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
- Content & Apps: title/keywords, owner, item type and sharing filters; cards show
  item type, owner, sharing, modification time and tags, with details, dependency
  and access-investigation links.
- Access Investigation: browse the audience accounts and choose an application,
  map or layer by name. The selected username and item ID are filled automatically.
  Dependencies uses the same item chooser. Known-ID lookup remains an advanced
  option.

Pages request at most 20 records. User/group sorting is forwarded to the fixed
Portal directory request on every page, rather than sorting only the current
page in the browser. Blank queries load automatically. Apply/Clear filters starts
at the first page; clearing also resets an unsubmitted form draft.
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
No live Portal change or credential transfer occurred. The whole-roadmap goal
and its scheduled follow-up remain paused while earlier-section enhancements
are selected; parked logging-settings work is separate and not accepted here.
