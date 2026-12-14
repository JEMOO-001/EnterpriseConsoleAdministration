# Changelog

All notable changes to this project are written down here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/) once the first release is tagged.

## [Unreleased]

### Added

- Setup guide (`/setup`) for the Portal address, sign-in, Server and gateway addresses.
- Settings > Session with three session-length presets, and Settings > Connections to edit
  Server and gateway addresses in the browser.
- Servers > Services, Certificates and Gateways pages (read-only).
- `CONSOLE_LISTEN_LAN=true` (or `--lan` / `npm run dev:lan`) to share the console with
  colleagues on a trusted local network.
- `SECURITY.md`, this changelog, issue and pull request templates, and a GitHub Actions
  CI workflow.

- Production run mode (`python scripts/backend.py serve --production`): HTTPS from one process
  with the built frontend, a public origin setting, and a Secure sign-in cookie. See
  `docs/PRODUCTION.md`.
- Access follows each person's own Portal role and privileges: People needs the view-members
  privilege, each People change needs its own administrative privilege, and Servers, Logs,
  Monitoring and Activity need an administrative role. The backend refuses what the pages hide.
- Settings > Activity: a record of every change to people, groups, roles and settings,
  kept in the Console database (new table, migration 0034), visible to administrators.

### Changed

- Both development servers now listen on this machine only (`127.0.0.1`) by default.
  Before, they listened on every network interface.
- Finished the rename to "Enterprise Console": header, package names, logger names and
  database application names. The sign-in cookie name changed, so existing console
  sessions end once after upgrading.
- `.env.example` now lists every setting, including session length and item sharing.

### Fixed

- Certificate test fixtures stay byte-exact on Windows checkouts (`.gitattributes`).
- Upstream error text is no longer shown raw in the browser or written to logs.

## Before this changelog

The project started as an internal tool and was cleaned up for open source in
December 2026. Earlier history is in the git log.
