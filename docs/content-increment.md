# Content, dependencies, and access increment

Sequence: Content & Apps inventory → item detail → Dependencies → Access investigation.
These are usable read-only portions of the larger administration product.

## Acceptance

- Search and paginate Portal-visible items, with type, owner, and sharing filters.
- Inspect allowlisted item metadata and configuration references without exposing raw secrets.
- Follow supported local item references into a bounded dependency graph; preserve cycles,
  duplicate links, missing/protected references, external sources, and extraction limits.
- Explain public-audience sharing restrictions and named-user sharing prerequisites along
  dependency paths. Never claim to have tested another user's session or service access.
- Keep external URLs as unverified evidence; never fetch arbitrary URLs from item data.
- Handle ArcGIS HTTP-200 errors, timeouts, malformed JSON, and response-size limits.
- Default to anonymous visibility. Support an optional backend-only Portal token through
  Esri's authorization header; never forward it to referenced external hosts or the browser.
- Provide working loading, error, empty, pagination, detail, and trace UI in the existing design.
- Verify domain behavior/security boundaries, inspect desktop/mobile, update docs, and commit.

## Limits

Graph inspection uses item metadata and supported item `/data` configurations, not a complete
reverse index, `relatedItems`, private app resources, custom JavaScript, or live service probes.
It has a maximum depth of 3, 25 nodes, 80 edges, a 20-second inspection budget, and a 2 MB
response limit. Incomplete inspection always remains explicit.

Named-user findings evaluate visible sharing prerequisites only. Group membership, account
state, and effective requests as that user require a later authenticated investigation slice.
Administration writes, Console sign-in, durable history, workers, and the remaining planned
sections remain outside this increment. Optional tokens are for trusted local use only.

## API references

- [Search](https://developers.arcgis.com/rest/users-groups-and-items/search/)
- [Item](https://developers.arcgis.com/rest/users-groups-and-items/item/)
- [Item data](https://developers.arcgis.com/rest/users-groups-and-items/item-data/)
- [Authorization headers](https://developers.arcgis.com/documentation/security-and-authentication/reference/http-authorization-headers/)

The item-data reference documents JSON configurations for maps/apps and downloadable binary
data for file items. Binary items are not parsed as JSON dependencies.
