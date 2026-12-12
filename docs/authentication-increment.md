# Portal authentication increment

The user confirmed Portal username/password sign-in for ArcGIS Enterprise 11.4
at `https://portal.example.com/portal`. This increment implements that built-in flow
for a trusted local Console. The remaining roadmap is in [roadmap.md](roadmap.md).

## Acceptance

- Sign in with a Portal account, validate the generated identity, and display its
  actual username, role, and expiry. A username alone is never a login.
- Keep the Portal token only in a bounded backend session; never return it or
  retain the password. No credentials in URLs, logs, or browser storage.
- Rotate opaque Console cookies and per-session CSRF state after identity changes.
- Enforce a 60-minute absolute cap, earlier Portal expiry, and 15-minute idle
  expiry. Status polling does not extend idle activity.
- Sign out server-side immediately. Invalid/expired sessions never fall back to
  a configured environment identity. Restarting the backend ends its sessions.
- Use the browser's own identity for all content/dependency/access reads. Clear
  private query results when identity changes, signs out, or expires.
- Preserve independent public health probes and explicit anonymous browsing.
- Bound login input, protect origins/CSRF, limit attempts, sanitize errors, and
  handle ArcGIS HTTP-200 error responses without credential retries.
- Exercise security boundaries with mock HTTP transports and a clearly labeled
  isolated UI fixture, inspect desktop/mobile, update documentation, and commit.

## API and ownership

`GET /api/auth/session` returns safe connection status and per-session CSRF state.
`POST /api/auth/login`, `/logout`, and `/anonymous` manage local sessions.
Identity/profile fields are allowlisted; session cookie values, passwords, and
Portal tokens are not response fields.

`expires_at` is the earlier absolute or idle deadline if no further content read
occurs. Polling does not extend it; completed reads cause the frontend to refresh
status. `context_id` scopes the browser query cache and is not an authentication
credential. `csrf_token` protects mutations and stays in memory, not URLs/storage.
Mutations require the exact `CONSOLE_ORIGIN`. Cookie names include an origin hash
to avoid fixture/live collisions, but host cookies are still shared across ports.

Login failures are generic and never retried automatically. Input is bounded to
8 KiB, username 128 characters, and password 512 characters. Five failed attempts
per 15 minutes apply to the local client address; the development proxy makes this
a shared local failure budget. Concurrent sign-in on one context returns 409.

Separate authentication models, Portal authentication client, session state,
domain service, API routes, and connection construction. React uses a shared
session lifecycle, small account/sign-in components, and typed API requests.

## Limits

No real Portal credentials were supplied to the agent. Successful live
authenticated verification must be recorded separately from synthetic tests.
Signing in to the original Portal tab does not establish a Console session.
Console sign-out does not sign out another Portal tab or promise Portal-wide
revocation of a legacy token.

The initial session store is per-process and in memory. This is localhost-only;
shared deployment, durable sessions, HTTPS termination, and Console role controls
need the later deployment increment. Local HTTP cookies have an explicit Secure
attribute exception; outbound Portal requests always use verified HTTPS.
Use one backend process without reload/workers; the store supports up to 16
authenticated and 256 other contexts. Any Portal role may use the current read-only
slice. Future write operations require separate action authorization and audit.

## Verification evidence

Backend lint/format and 101 tests passed in the final integration tree. Original
tests were not weakened. New tests use controlled clocks and synthetic HTTP to
check identity, safe input/errors/logs, cookie rotation, CSRF/origin, attempts,
capacity/account switching, cross-browser isolation, idle/absolute/token expiry,
stale cookies, no environment identity fallback, and late-response withholding.

Browser verification uses the explicitly labeled isolated fixture: owner sees
four items, reader/anonymous three. Invalid sign-in, reload, account switching,
sign-out, expired-session recovery, responsive layouts, and keyboard focus were
observed. Two frontend regressions use the real query client to verify same-context
polled expiry, in-flight cancellation, identity changes, and fail-closed cache
cleanup. Run them with `npm test` in the frontend directory. The real-target
screen displays the configured Portal but no valid live login was attempted.

Claude implemented the backend through the explicitly requested claude-delegate
skill. The orchestrator reviewed its full tree, returned concrete findings, and
reran the gates independently. The resumed Claude review fixed capacity/account
replacement, HTTP token-expiry handling, the origin environment name, and the
reported idle deadline. An independent finish review found the same-context
expiry-cache gap; that now has a focused regression and shared cleanup path.

SSO/OAuth, MFA interaction, automatic password-based renewal, user/group search,
effective-user service testing, Portal writes, persistence, and workers are outside
this increment. Access Investigation's username remains the investigation subject,
separate from the signed-in operator.

## Primary API references

- [Generate Token](https://developers.arcgis.com/rest/users-groups-and-items/generate-token/)
- [User Self](https://developers.arcgis.com/rest/users-groups-and-items/self/)
- [Authorization headers](https://developers.arcgis.com/documentation/security-and-authentication/reference/http-authorization-headers/)

The built-in flow exchanges credentials through HTTPS POST and then validates
the actual token identity. Referer-bound tokens use the same configured Console
referer on subsequent requests. OAuth/PKCE remains the route for a later SSO flow.
