# Monitoring foundation review — partial step 6

2026-10-08. Scope: backend Portal/Server log reader, existing usage-report reader,
configured current-registration resolver and small shared path/alias guards.
No protected HTTP routes, UI, storage, collectors, live tail or agent is approved.

An independent agent reviewed current production source and regression cases read-only.
It did not run tests, inspect live targets or change code. Root corrected and tested:

- Huge log integers: bounds precede finite conversion; missing elapsed preserves events.
- Same-page multiplicity: repetitions retained; matched boundary overlap is explicitly
  uncertain because ArcGIS does not provide a stable event identity.
- Service/component semantics: native Server component filtering is independent of
  service source names; incompatible source/component choices fail before contact.
- Large report definitions: verified bounded prefixes survive; undeclared/missing/
  repeated series remain partial rather than summed or silently complete.
- Malformed Unicode: identifiers fail inside safe validation; endpoint segments and
  aliases reject unencodable/unprintable text rather than raising encoding failures.
- Ambiguous registrations: matching public/admin pairs are counted before validating
  the sole ID, so a valid row plus an invalid-ID duplicate cannot authorize exchange.

Final narrow verdicts cleared those corrections with no material finding remaining
in this reviewed slice. This does not approve missing source authorization or later
route/storage/WebSocket composition.

Root verification: full backend **718 passed, ten optional PostgreSQL skips**, Ruff
lint and122-file formatting; **99 focused monitoring cases** passed. Tests use the
actual InventoryClient and SessionStore with synthetic HTTP at the remote boundary.
No live credentials, host changes, Portal mutations or new dependencies were used.
Frontend and schema are unchanged. Real setup and full-roadmap verification remain.
