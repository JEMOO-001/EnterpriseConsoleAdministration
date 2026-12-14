# Security policy

Enterprise Console talks to an ArcGIS Enterprise Portal with the signed-in operator's own
account, and it can be configured to make changes. Please treat security problems
seriously and report them privately.

## Supported versions

Only the latest commit on `main` gets security fixes. The `dev` branch is where new work
lands first and is not a release.

## Reporting a vulnerability

Use GitHub's private reporting: open the repository's **Security** tab and choose
**Report a vulnerability**. Please do not open a public issue for a security problem.

Include what you can:

- what an attacker could do, and what they need first (network position, an account, a role)
- the steps to reproduce, against a test Portal or the built-in UI fixture
- the commit you tested

Never include real Portal addresses, tokens, passwords or customer data in a report.
Use `https://portal.example.com/portal` and synthetic accounts instead.

You should get a first answer within 7 days. Once a fix is ready it is released on `main`,
and the report is credited unless you ask otherwise.

## Scope and known limits

The console is built for one trusted machine. These are known limits, not
vulnerabilities, and are listed in the README's "Security model and limits" section:

- The development servers speak plain HTTP and listen on `127.0.0.1` by default;
  `CONSOLE_LISTEN_LAN=true` (or `--lan` / `dev:lan`) opens them to the local network so
  colleagues can share one console. For a team, use production run mode over HTTPS
  (`docs/PRODUCTION.md`).
- The Console has no roles of its own: what a person can see and do follows their ArcGIS
  Enterprise role and privileges as Portal reports them at sign-in (administrative areas
  need an administrative role). Portal still enforces its own rules on every call.
- Write actions are off by default and need explicit settings, a preview and a confirmation.

Exposing the console beyond a trusted local network is unsupported.
