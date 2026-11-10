# Item-group sharing controller review — 2026-10-22

CURRENT2026-10-23: Initial independent source review returned; Claude same-session
corrections were fully reviewed and local-green259backend/43.72s and311frontend/
2412.0734ms plus lint/format/types/build (main496.64kB/panel4.09kB). New independent
correction closure remains pending because the original reviewer authored rework.
See checkpoint-2026-10-23-review-corrections.md and CURRENT continuation. Historical
220/307 proof below predates these changes; native/mounted/product limits persist.

Implementer: Codex ordinary-usage fallback during the actually reported Claude
limit. This is locally verified, not independently accepted or production-tested.
No source was transferred to a new Claude job for this increment yet.

Manual review covered the complete new service/report/API/connection/operation
registration and fixed runner additions, the reused current metadata and group
parser/client boundaries, the strict frontend client, lazy panel integration,
private cache-family addition and all new/existing-test changes. Old test
assertions remain; no dependency, test framework or live fixture was added.

Corrections during review: require primitive enum strings rather than coercing
untrusted JSON values; reject invalid/ambiguous UTC calendar times; use a separate
signed-in cache family instead of the public-capable item family. A real pending
client request is tested through QueryClient cancellation when anonymous session
verification retains the same context. No raw extra group fields survive the
closed projection. Existing final session confirmation after durable trace
completion remains in the shared request dependency. No sharing writer or broad
audience overwrite was introduced.

Final fixed local checks:
- `python scripts/backend.py check --slice content-browse`: owned57306 TERMINAL0,
  220 passed/29.98s, Ruff and17-file formatting clear. Includes new real-app/
  synthetic-native/session cases and existing content/access/auth regressions.
- Frontend307 passed/1407.5172ms, lint, formatting check, TypeScript and production
  build all clear after the final reconnect option/cap regression change.
- Main496.59kB; lazy ItemSharingPanel3.65kB, reverse20.02kB. No bundle warning or
  raised threshold. Backend was unchanged after its final check, so it was not rerun.

The 307 Node tests exercise the API/parser/cache behavior; they do not mount the
React panel. Mounted initial loading, refresh/error withholding, group navigation,
account transitions, accessibility and mixed-direction titles remain pending.
Actual Enterprise11.4 item-groups visibility/permissions and upstream variations
also remain pending. This is not full ACL, named-user effective access, complete
sharing matrix, preview/apply/recheck or product completion.

Independent READ-ONLY exact Opus5.5 High review is prepared in
claude-item-group-sharing-final-review.md after the reverse combined delta and
section-recovery reviews. The former Claude reset08:10UTC has passed. At18:13/
18:14UTC normal usage status returned Transport closed, so no new Claude job was
started. Preserve source and continuation for the next normal availability check;
do not bypass providers or infer actual quota exhaustion from this transport error.
The exact source/test/doc checkpoint was staged successfully with all older staged
work preserved. The attempted automation prompt update returned Transport closed
and was not saved; the current repository continuation is authoritative, and the
previous saved prompt already requires reading it first. No app-storage workaround
was attempted. Restore the reminder checkpoint text through the normal app tool
when connected, keeping the existing hourly minute10 schedule and same chat.
