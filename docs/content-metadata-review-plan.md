# Next local content validation slice — 2026-10-22

Codex ordinary-usage fallback is the sole author while Claude is actually limited
until05:20Africa/Cairo2026-10-22 (02:20UTC). No Claude retry before reset, competing
writer, paid/reset/API usage, live Portal or browser/server action. Gateway/catalogue
local checkpoints are saved; their independent fallback review remains queued.

Implement bounded read-only metadata-presence checks in existing item details,
using the SAME already-authorized item metadata GET. Fixed7 fields: title, tags,
summary/snippet, description, thumbnail, credits/accessInformation, terms/licenseInfo.
States provided/missing/unknown. Omitted/malformed metadata remains unknown;
explicit null/blank/empty values are missing. Provided means a non-empty returned
field, not semantic quality, valid media, legal compliance or working user access.
Do not return or render raw description/HTML, thumbnail URL or legal text. No fetch
of assets/URLs, metadata mutation, new native request or score invented from presence.

Keep optional/backwards-compatible ItemDetail projection, separate pure typed
backend validation and small lazy React presentation. Existing identifier validation,
metadata/data/dependency bounds, session/context cancellation and private caches
remain. No new API/cache family. Show useful missing/unknown states automatically
on opening an item; do not make the operator search again to see them.

Primary item metadata source checked publicly, never the actual Portal:
https://developers.arcgis.com/rest/users-groups-and-items/item/ . Known fields are
documented; lastViewed is explicitly Online-only and is excluded. No raw completeness
score or current-version property is assumed for11.4. Full content best practices,
reverse dependencies, sharing matrices and governed fixes remain later work.

Expected files: content models/service + new metadata projection; content types/API
+ small API projection; ItemDetailPage + lazy MetadataReview component; synthetic
backend actual-client/ASGI and frontend API tests; bounded runner; feature/security/
controller docs. No production dependency/config/schema or protected test file.
Run focused backend plus frontend tests/lint/format/types/build; keep warning limit.
Independent final fallback review and mounted/native/full-product proof stay pending.
