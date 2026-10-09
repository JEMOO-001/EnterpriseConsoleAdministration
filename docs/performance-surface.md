# Private operation timing surface

This bounded Performance extension preserves the Evidence Workspace in DESIGN.md:
Segoe UI, blue actions, slate shell, ruled white evidence sections and contained
tables. It reuses operation facts, statuses, pagination and session recovery;
no visual tokens or decorative charts are introduced.

Operator task: select a retained private Console operation, inspect its measured
span and recorded steps, compare earlier matching operations, and follow ranked
evidence back to the recorded step or trace. Selection and refresh are explicit
reads. The API retrieves only the current exact Portal/account's records.

Measured duration and wall-clock interval are separate facts. Missing values
stay Unknown; a real zero remains zero. Inconsistent timestamps, overlapping
steps, omissions and unfinished operations cannot establish phase coverage.
Historical nearest-rank median/p95 require at least five eligible earlier samples
and are Console operation comparisons, not a service or time-of-week baseline.
Failure evidence ranks recorded observations without presenting an inferred
underlying cause as proven.

Required states: no selected trace, empty retained page, loading, private404,
expired account, actual success/failure, insufficient history, absent/zero timing,
limited step coverage and timing inconsistency. Account changes and expiry purge
the diagnosis query family and cancel late reads. Long evidence references wrap;
the focusable step table contains horizontal overflow at mobile width.

Verification targets:1440px desktop and390px mobile plus actual browser viewport.
Use the real application/session/storage composition and synthetic upstream peers.
Capture a real recorded successful read and HTTP200 ArcGIS-body failure; inspect
actual selection/trace links, baseline availability and keyboard table access.
At most two root capture rounds; fresh independent review follows the source and
saved captures. No detector pass, native connection or full step7 completion is
claimed. End-to-end probes, service baselines, resource correlation and incident
timelines remain separate implementation work.
