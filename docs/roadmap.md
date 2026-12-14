# Roadmap

The console is early-stage. Reads are implemented and covered by tests; writes are
implemented but disabled. This page lists the work that is not finished, roughly in the
order it is likely to be taken.

## Next

- **Live acceptance.** Run every read and every gated write against a real ArcGIS
  Enterprise 11.4 deployment and record the result per capability.
- **Deployment packaging.** A supported install path for one machine on a trusted local
  network, with migrations applied at startup and a documented upgrade step.

## Later

- **Scheduled database and host metrics.** Scheduled collection exists; long-term
  rollups and the full metric surface do not.
- **Additional sources and transports.** The transport layer is fixed and supervised;
  adding a source is a deliberate change, not configuration.
- **Retention and capacity.** Retention is fixed in code per data type. Making it
  configurable needs a storage budget first.
- **Data source move and gateway switch (the changes themselves).** Servers > Data stores and Servers >
  Gateways can write a plan and checklist for each move, with a way back. Nothing is changed by the
  Console. The writes are not built: they change live infrastructure, so they wait for a test
  deployment where they can be run and recovered before they are offered.
- **Further write actions.** Any new write keeps the same shape: off by default, an exact
  grant, a preview, a recheck and a supported recovery path.

## Out of scope

- Multi-tenant or hosted operation. The console is single-deployment and single-origin.
- Anything that needs a credential the console does not already hold. Outbound requests
  go to the one configured Portal base URL and to explicitly allowlisted inventory
  targets, and discovery never widens that set.
