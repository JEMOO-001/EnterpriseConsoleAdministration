# Production run mode

The default way to run the Console (`python scripts/backend.py serve` plus `npm run dev`) is
for one person on one machine. **Production run mode** is for a team: one process, one HTTPS
address, the built pages served by the backend, no Vite.

It does not add accounts of its own. Everyone still signs in with their own Portal account,
and Portal decides what that account may do. What the Console adds is who may start a change
at all ([Team](#who-can-make-changes)) and a record of every change ([Activity](#the-activity-record)).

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
- Setup, the writes switch and the team list can still only be changed from a browser on the Console
  machine itself (open `https://127.0.0.1:8443` there; the certificate name will not match, which
  is expected).
- Portal writes stay off until you switch them on and each change still needs a preview and a confirmation.

## Who can make changes

**Settings > Team** lists who may make changes through the Console. A person is either *view only*
(can look at everything, cannot start a change, not even a preview) or *can make changes*.
Anyone not listed gets the default you pick. Out of the box the default is *can make changes*,
exactly as before; for a shared Console, set it to *view only* and list the people who may change things.
The list is saved on the Console machine and can only be edited from it, so nobody can promote themselves.

## The activity record

**Settings > Activity** shows every change made through the Console, newest first: who, what, which
person or group, and whether it worked. All signed-in people see the same record, so a colleague can
see what happened while they were away. It never holds passwords, tokens or imported files. It lives in
the Console's own database (SQLite by default; use PostgreSQL for a team, see the README) and is not
removed with old job records.

## Still true

- Back up the database and `.runtime/` (it holds the saved settings, the team list and the writes switch).
- Keep the Console off the public internet. A trusted network or a VPN in front is still the right place for it.
- Update by pulling, rebuilding the pages (`npm run build`) and restarting.
