# Selection-first pickers — 2026-11-15

Interaction rule for all remaining logic: the user **selects** an existing
thing from a list — never types a 32-character item ID, group ID, or
username. The ID stays underneath, hidden, only as small grey text with a
copy button if ever needed. The ID-based API stays underneath for the
backend; the flow is selection-first.

## Picker endpoints

| Picker | Endpoint | Search | What each row carries |
| --- | --- | --- | --- |
| Items | `GET /api/content` | `q` (title clause, e.g. `title:"Water"`), `item_type`, `owner`, `sharing`, `start`, `num` | `id`, `title`, `item_type`, `owner`, `sharing`, `modified_ms`, `tags` |
| Groups — mine | `GET /api/groups?mine=true` | `q` (title substring), `start`, `num`, `sort`, `order` | `id`, `title`, `owner`, `access`, `member_count`, `member_type` |
| Groups — global search | `GET /api/groups` | `q` (literal phrase), `start`, `num`, `sort`, `order` | same rows, `member_count` from the search row when Portal reports it, `member_type` null |
| Users | `GET /api/users` | `q` (literal phrase), `start`, `num`, `sort`, `order` | `username`, `full_name`, `role`, `access`, `disabled` |

All four require a signed-in session (`401 SIGN_IN_REQUIRED` anonymous,
`401 SESSION_EXPIRED` for an ended session) and return
`{total, next_start, start, scope, checked_at}` pagination plus the rows.
`?mine=true` is a query parameter, not a separate route, so it cannot
collide with `/api/groups/{group_id}`.

## Why `?mine=true` exists — the "0 of 0" groups bug

On 2026-11-15 the Console Groups list at `/groups` showed "0 of 0" for
portal.admin even though he owns the Sample Group group. The global group search
(`community/groups?q=*`) is index-based and may miss a private group the
caller owns; a selection list fed only by it is useless for sharing.

`GET /api/groups?mine=true` reads the signed-in user's own profile
(`community/users/{username}` → `groups`), which is authoritative for the
groups they own or belong to — also the only groups an item can be shared
to. Each row's `member_type` comes from the profile entry's
`userMembership` (only when it names the signed-in username, as
`user_detail` already does), and `member_count` is filled from the member
list total (`community/groups/{id}/userList`, one row, total read) where
the profile did not report it; a failed count read leaves `null`, never
zero. Title-substring `q` filtering, sorting and pagination happen
in-memory over the profile list (bounded at 100 memberships).

Note the timing nuance: the 11:07 EET "0 of 0" reading predates the Sample
Test group's creation (11:10–11:12 EET), so it may have been correct at
the time. The mine listing is the robust fix regardless — owned groups
always appear.

## Where selection is used

- **Sharing (share/unshare):** the Sharing actions form picks the group
  from `?mine=true` and the subject user from `/api/users`; the item is
  already picked from the content list on the item page. The selected
  group ID shows as small grey text with a Copy button; a manual ID entry
  stays available as a collapsed fallback ("Enter a group ID instead").
  If either list fails to load, the form falls back to typing.
- **Administration, alerts, monitoring, investigations:** the same rule —
  every target (item, group, user, service) is chosen from a list/search,
  never typed as an ID. Alert probes are a fixed enum; webhooks are picked
  by name from the list; investigations take the item from page context.
  No new endpoints were needed for those: they reuse the pickers above.

## Tests

- `tests/test_directory.py`: the mine listing contains the owned group
  even when the global search returns nothing (the bug scenario), name
  search and pagination over the mine list, search-row `memberCount`
  reported without an extra read, user picker name search.
- `tests/test_content_browsing.py`: item picker searches by title + type
  and returns the selection fields.
- `frontend/tests/group-sharing-actions.test.ts`: picker label formatting
  (`"Sample Group — alice · private · owner · 1 member"`,
  `"Alice A (alice)"` / `"bob"`).
