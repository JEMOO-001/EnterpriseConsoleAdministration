# Bounded metadata and configuration address coverage

CODEX direct implementation and self-review, 2026-10-24. English and NO CLAUDE
remain the latest human instructions. This closes the concrete N7 metadata,
closed address-key and non-comparison gaps locally, within the bounds below.

## Supported observations

An explicit URL page now compares the current item's sanitized metadata url and
configuration fields named url, serviceUrl or layerUrl, case-insensitively.
Metadata is reported at item.url; configuration paths retain their field names.
The existing parser still ignores sensitive subtrees, arbitrary string fields,
resources and custom code. These are closed JSON field conventions, not a claim
that every native app/version layout has been accepted.

A metadata match may remain a current positive when configuration reading finishes
with an unavailable/malformed result. The page remains incomplete in that case.
A budget cancellation still withholds any source observation that did not finish.
No match proves service health, effective access, unused content or deletion
safety. An app launch address that cannot be compared to a service/layer address
is incomplete URL evidence, not a negative service check.

Rejected metadata URL values carry an internal typed uncertainty flag instead
of their raw value. Non-service configuration assets carry a separate typed
URL-comparison flag. They retain the accepted item-ID extraction result and
empty note behavior. Malformed/unusable reference values retain existing global
extraction limits. Picture-symbol simple image names are exempt only at their
own url field; serviceUrl/layerUrl do not inherit that exemption.

The existing source URL parser removes query/fragment text and normalizes its
usual authority fields; exact path, encoding and trailing-slash distinctions,
the strict selected-address rules and privacy projection are unchanged.
Both metadata and configuration positives are deduplicated by path and retain
the existing three-path sample plus N8 omission flag.

## Safety and bounds

At most10 saved source IDs/page, at most20 fixed metadata/configuration GETs,
the same20-second cooperative observation budget, process/native request gates,
owner/run/revision/current-final lease/CSRF/trace rules. The selected URL is never
contacted or persisted. No dynamic destination, extra GET, external send,
automatic replay, schema/index/cursor/retention change, or new native API.

The common extractor also recognizes the closed alias fields during ordinary
forward observations and later explicit index work. Its existing200-reference/
depth/work caps and sensitive-key rules remain. This does not create a durable
URL index or automatically advance/refresh any saved index.

## Minimal manifest

Production:
- backend/app/content/extractor.py
- backend/app/content/service.py
- backend/app/dependencies/reverse_url.py
- backend/app/dependencies/reverse_url_models.py
- frontend/src/features/dependencies/ReverseUrlReferences.tsx

Synthetic tests: backend/tests/test_content.py, backend/tests/test_reverse_url.py.
Read-only support: approved IndexPortal test peer, existing fixed runner, shared
Sharing/session and reverse API boundaries, project development/security/DESIGN
guidance and the full specification content/dependency section. Protected
test_config.py source, real data, ignored runtime artifacts and credentials were
not inspected. No external session or independent reviewer was launched.

## Exact proof and corrections

Pre-production RED owned22517/2a1ddc TERMINAL1:3failed/106passed/26.93s. The
combined metadata/alias route returned no positive rows; two non-comparable
address cases failed to mark incompleteness. The fixed maxfail3 stopped before
later metadata and extractor variants; those are final-green only.

First implementation check owned41219/873c15 TERMINAL1:2failed/488passed/90.44s.
It caught two old asset/mixed-reference assertions: URL comparison uncertainty
had incorrectly changed whole-configuration limited/notes. Those assertions were
retained. The correction introduced separate typed URL-comparison evidence.
One formatted text replacement did not land; the tool returned a textual
not-found result without isError:true. The next owned82652/17890b TERMINAL1
still failed3/182passed/31.42s. The exact fresh-source branch was then corrected,
its successful edit and source read-back verified before the final fixed run.
This intermediate failure is not new independent proof or an old-tree feature red.

FINAL owned96164/5faa19 TERMINAL0:491backend/89.22s/Ruff23; formatteracad48.
Content formatter1bca71 also exited0 for the newly added content tests.
Actual isolated ASGI/temp-storage checks cover metadata with unreadable config,
closed aliases, credentials/non-comparable/wrong native metadata, preservation
of independent positives, fixed8GET configured synthetic host reads, no selected
URL/secret persistence and unchanged saved run. Unit cases preserve sensitive
subtrees, ignore arbitrary custom strings and separate non-service assets from
item-ID completeness. Existing authority, concurrency, budget and index checks
remain green.

Frontend text only: lintd4aa26, format ef29a1 and types/build906d1c exited0:
main497.04kB, lazyAlerts63.21kB, reverse28.79kB, no warning. Existing381frontend/
1933.7264ms is retained without a settled rerun; Node does not mount JSX or prove
the copy/layout. Complete changed production/test diffs were self-reviewed and
no old assertion changed. Prior480reverse and other scoped results overlap and
must never be summed.

Independent N6/N7/N8/later alert acceptance, mounted/native checks, consolidated
verification and full product/deployment completion remain pending. Arbitrary
custom fields/code/resources, relatedItems11.4 wire details, global/transitive/
registered URL indexing and the wider roadmap remain unfinished.
