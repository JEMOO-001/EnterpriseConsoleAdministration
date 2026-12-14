# Production run mode

The default way to run the Console (`python scripts/backend.py serve` plus `npm run dev`) is
for one person on one machine. **Production run mode** is for a team: one process, one HTTPS
address, the built pages served by the backend, no Vite.

It does not add accounts of its own. Everyone still signs in with their own Portal account,
and Portal decides what that account may do. What the Console adds is pages and actions that follow
each person's Portal role ([access](#who-can-use-what)) and a record of every change ([Activity](#the-activity-record)).

## What you need

- A machine that stays on, with the Console's usual requirements (Python 3.12+, Node.js 22.12+ once to build).
- A certificate and private key for the name people will use, as PEM files. An internal CA or a public
  CA both work. A self-signed certificate works for a trial, but every browser will warn.
- A name or address that points at that machine, for example `console.example.com`.

## Start it

1. Build the pages once, and again after every update:

   ```bash
   cd frontend && npm ci && npm run build && cd ..
   ```

2. Add these lines to `.env` (see `.env.example`):

   ```dotenv
   CONSOLE_PUBLIC_ORIGIN=https://console.example.com:8443
   CONSOLE_TLS_CERT_FILE=/path/to/certificate.pem
   CONSOLE_TLS_KEY_FILE=/path/to/private-key.pem
   ```

   The origin is exactly what people type in the browser: `https`, the name, and the port if it is
   not 443. The key file is a secret: keep it readable only by the account that runs the Console.

3. Start it:

   ```bash
   python scripts/backend.py serve --production
   ```

   It refuses to start if the pages are not built, the origin is not `https://`, or a certificate
   file is missing. Port 8443 is used unless you pass `--port`.

People then open `https://console.example.com:8443` and sign in.

## Behind a reverse proxy instead

If IIS, nginx or another proxy on the same machine already ends HTTPS for you, set only
`CONSOLE_PUBLIC_ORIGIN` (the address people use at the proxy) and leave the two certificate lines out.
The Console then listens on `127.0.0.1:8000`, and the proxy forwards to it, keeping the `Host` header.
Add `CONSOLE_LISTEN_LAN=true` only if the proxy is on a different machine.

## What changes in production mode

- Only the public address is accepted as the browser's origin and `Host`, plus this machine's own
  loopback address so setup can still be done here. The local-network ranges that the default mode
  accepts are not.
- The sign-in cookie is marked `Secure`, `HttpOnly` and `SameSite=Strict`.
- Setup and the writes switch can still only be changed from a browser on the Console
  machine itself (open `https://127.0.0.1:8443` there; the certificate name will not match, which
  is expected).
- Portal writes stay off until you switch them on and each change still needs a preview and a confirmation.

## Who can use what

Access follows each person's own **ArcGIS Enterprise role and privileges**, which Portal reports when they
sign in. The Console has no list of its own: Portal is the ceiling, and the Console shows only what Portal
would let that person do.

| Area | Who sees it |
| --- | --- |
| Home, Items, Problems, Sharing | Everyone (what they may *change* is still Portal's decision) |
| People | Roles with the *view members* privilege (`portal:admin:viewUsers`); the Administrator role has it |
| One kind of People change (create, disable, delete, roles, groups...) | Roles with that change's own administrative privilege, for example `portal:admin:disableUsers` |
| Servers, Logs, Monitoring, Settings > Activity | The built-in Administrator role, or any custom role with an administrative (`portal:admin:*`) privilege |

So a Publisher never sees People or the server pages, and cannot start those changes even by calling the API
directly: the backend checks the same rules. Pages and buttons a person cannot use are hidden.
If Portal does not report a person's privileges, nothing beyond their role is offered; the Administrator
role always works. Change what someone may do by changing their role in Portal; the Console picks it up the
next time they sign in.

## The activity record

**Settings > Activity** shows every change made through the Console, newest first: who, what, which
person or group, and whether it worked. All signed-in admins see the same record, so a colleague can
see what happened while they were away. It never holds passwords, tokens or imported files. It lives in
the Console's own database (SQLite by default; use PostgreSQL for a team, see the README) and is not
removed with old job records.

## Still true

- Back up the database and `.runtime/` (it holds the saved settings and the writes switch).
- Keep the Console off the public internet. A trusted network or a VPN in front is still the right place for it.
- Update by pulling, rebuilding the pages (`npm run build`) and restarting.
