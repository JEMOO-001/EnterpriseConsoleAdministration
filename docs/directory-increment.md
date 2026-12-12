# Users, groups, and roles increment

Mode: Operate. Extend the existing Console with read-only account and membership
inspection. Keep the established navigation, tokens, forms, tables, recovery
patterns, and English terminology. Optional enhancements remain later work.

## Acceptance and behavior

- A verified Console session searches users visible to its Portal identity.
- Exact username inspection reads a profile directly, independently of the index.
- Account details show allowlisted profile facts, reported role/custom-role ID,
  privilege codes, and profile-returned groups. Missing and empty remain distinct.
- Membership type is accepted only when Portal attributes it to the inspected user.
- Groups have visible search, metadata inspection, and separate paged member reads.
- Custom roles and their reported privileges appear only when Portal permits them.
- Anonymous, expired, denied, unavailable, empty, and truncated states stay explicit.
- Existing health, content, dependency, sharing, and sign-in behavior is preserved.

This increment has no Portal writes, user impersonation, complete organization
inventory promise, or effective-access conclusion. Access Investigation still
shows sharing prerequisites; joining observed memberships is the next increment.

## Read contracts

| Console GET | Portal GET | Purpose |
|---|---|---|
| `/api/users?q=&start=&num=` | `community/users` | Visibility-scoped indexed search |
| `/api/users/detail?username=` | `community/users/{encodedUsername}` | Exact profile inspection |
| `/api/groups?q=&start=&num=` | `community/groups` | Visible indexed groups |
| `/api/groups/{group_id}` | `community/groups/{group_id}` | Group metadata |
| `/api/groups/{group_id}/members?start=&num=` | `community/groups/{group_id}/userList` | Paged users and separately reported owner |
| `/api/roles?start=&num=` | `portals/self/roles` | Custom roles with `returnPrivileges=true` |

Search text is a bounded literal phrase; blank text requests `*`. Advanced query
syntax is outside this UI. The Console accepts start 1–10,000 and num 1–50; the UI
uses 20. Pagination validates integer counts and advancing positions, including
JavaScript exact-integer bounds. A next position above 10,000 stops UI paging and
asks for narrower search; it does not invalidate otherwise valid evidence.

Usernames are trimmed, bounded to 128 printable characters, rejected for unsafe
path delimiters or traversal, then encoded as one path segment. Enterprise-style
Unicode, domain backslash, and email-shaped usernames are supported by the read
contract. Group IDs must be 32 hex characters. Invalid directory inputs receive a
safe 422 message without echoing input or contacting Portal.

## Evidence limits

Community search is identity-scoped and indexed. A missing result may be private,
outside visibility, or absent from the index. No result proves that an account is
absent from the organization. Exact lookup also follows Portal permissions.

Profile-returned groups are capped at 100; privileges at 256. Truncation is labeled.
Absent/null fields stay unknown; explicit empty lists stay empty. Invalid required
fields or malformed pagination fail safely rather than fabricating empty evidence.
Reported role labels never expand into invented privilege lists.

Group metadata and member-list permission are independent. A failed member read
retains valid metadata and displays the failure. The owner is reported separately;
the Console neither appends a fabricated owner member nor rewrites Portal's member
page. Custom roles include only entries Portal returns, which may include pre-built
custom roles; the catalog is not a list of every built-in role.

## Session and privacy boundary

All six directory reads require a verified browser session. Anonymous requests
fail before upstream access; stale/expired sessions cannot fall back to the CLI
token. Requests reuse the fixed HTTPS Portal, TLS verification, header-only session
token, no redirects/retries, four-request gate, and 2 MiB response ceiling.
Late responses after logout or expiry cannot return protected data.

React query families include the session context. Transitions cancel and remove
old directory results, including when an anonymous/expired state retains the same
context. Safe DTOs omit email, raw profile fields, quotas, and credentials. Input
and upstream errors are sanitized; HTTP informational request logging and access
logs are disabled by the local helpers. Usernames/search terms remain in local
browser URLs. Durable audit, deployment controls, and Console write authorization
remain later increments.

## Verification evidence — 2026-10-07

Independent backend lint, formatting, and 228 tests passed (101 existing plus 127
directory regressions). Three frontend cache tests, lint, format, TypeScript, and
production build passed. No dependencies or environment variables were added.

The isolated fixture verified owner-to-reader search visibility (26 to 25 users),
user pages 20+6, exact profile lookup, attributed/unconfirmed memberships,
omitted memberships/privileges, empty search, failure/retry, group filtering,
member pages 20+4, role privilege omissions, profile/catalog denial, member denial
with retained metadata, logout, and expired-session recovery after backend restart.
Anonymous recovery restored only three public content rows and the directory gate.
Screens were inspected at 1440, 390, and the user's 643px panel width; mobile
tables scroll within their result region. The live configured Console gate was
checked without submitting credentials. Successful target authentication and live
directory reads remain unverified.

The finish verdict and design comparison are recorded separately in
[the review](directory-review.md) and [design evidence](directory-design-evidence.md).
The shell allowlist prevented the design-tool launcher/detector from running;
source and screenshot review provide the available evidence, not a detector pass.

## Primary API references

- [Esri User Search](https://developers.arcgis.com/rest/users-groups-and-items/user-search/)
- [Esri User](https://developers.arcgis.com/rest/users-groups-and-items/user/)
- [Esri Group Search](https://developers.arcgis.com/rest/users-groups-and-items/group-search/)
- [Esri Group](https://developers.arcgis.com/rest/users-groups-and-items/group/)
- [Esri Group Users List](https://developers.arcgis.com/rest/users-groups-and-items/group-users-list/)
- [Esri Roles](https://developers.arcgis.com/rest/users-groups-and-items/roles/)

The paginated `userList` endpoint is used; deprecated group `users` is not.
