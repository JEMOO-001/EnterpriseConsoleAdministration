# Automatic item metadata review

Implemented by authorized Codex ordinary-usage fallback2026-10-22 while Claude was
session-limited. Local verification is complete. Independent source review is closed
with no blocker; controller evidence is in item-metadata-independent-review-2026-10-22.md
(owned64499 TERMINAL0). Native/mounted/full-product acceptance remains pending.

Opening an item now automatically shows seven metadata-presence checks: title,
tags, summary, description, thumbnail, credits and terms of use. They reuse the
same existing item metadata GET; there is no extra inspection request, asset fetch,
new route, credential, background job, cache family or mutation.

| Result | Meaning |
|---|---|
| Provided | A non-empty value of the expected type was returned |
| Not provided | Portal explicitly returned null, blank text or an empty tags list |
| Not verified | The field was omitted, malformed or outside the bounded tags review |

Tags are inspected only as at most50 non-empty strings, matching the existing
projection cap; malformed/over-cap lists are unknown, not proof of missing tags.
For descriptions this checks returned text presence, not meaningful HTML content.
No thumbnail URL is fetched or verified. Credits/terms presence is not legal advice
or compliance. There is no invented quality score, dependency health or effective
user-access conclusion.

The backend projects only fixed field/state pairs. Raw description HTML, thumbnail
URLs, credits, terms and unrelated upstream properties remain outside the DTO.
Known fields follow the public [item resource](https://developers.arcgis.com/rest/users-groups-and-items/item/);
Online-only lastViewed and version-specific completeness claims are excluded.

The optional7-entry ItemDetail extension preserves older models and results. The
frontend accepts absent/null review as not included; otherwise it verifies the
closed unique seven-field contract, refuses malformed evidence with fixed text,
drops extra properties and renders fields in fixed order. The small lazy panel
uses semantic text and the existing design tokens, with a loading status. Opening
an item displays the review without another search or button.

The existing request signal, session-expiry handling, context-keyed item cache and
account purge remain. No new query family needs separate invalidation. Anonymous/
signed-in content authority, item ID validation, no-store response and read-only
methods are unchanged. Native metadata/configuration reads remain bounded as before.

Final local gates: owned7043 TERMINAL0,194 backend tests/29.03s, Ruff/nine-file
format clear. Frontend281 passed/1059.0298ms; lint/format/types/build clear. Main
499.07kB, lazy MetadataReview0.69kB, no bundle warning. Synthetic actual-client/ASGI
and frontend API cases verify empty/omitted/malformed distinctions, privacy/no
extra native request, old results, closed projection, cancellation and genuine401.
No running UI, real Portal or host was contacted. No old test assertion was relaxed.

This is one content-validation slice. Dependency validation/indexing, sharing
matrices, broader best practices and governed edit/share fixes remain unfinished,
alongside the rest of roadmap8–13 and remaining monitoring/performance work.
