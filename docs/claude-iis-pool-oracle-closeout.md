# Test-oracle closeout only

Resume SAME f3137f03-427b-4789-8236-060f0405b48b, exact Opus5.5 High, normal writer.
Round1 owned18187 TERMINAL0 reports actual3fail/167pass RED then1034backend/273front
GREEN. Source/tests/runner frozen for Codex review. No provider limit or competing
job is active. Original privacy/tool/live/usage exclusions remain; no runtime reads.

Make ONLY this small test correction in backend/tests/test_agent_iis_pools.py:

- STATE and RECYCLES currently come from production COUNTER_NAMES. The expected
  native paths/fake provider must independently anchor the documented contract,
  so replace that unpack with the two literal strings 'Current Application Pool
  State' and 'Total Application Pool Recycles'. Keep all actual driver code and
  path/resource assertions unchanged. A typo in production names must fail tests,
  not automatically update their expected counter names.
- Correct the test constant INVALID_DATA from0xC0000BC6 to the documented
  PDH_CSTATUS_INVALID_DATA0xC0000BBA. The existing exact primary error-code reference:
  https://learn.microsoft.com/en-us/windows/win32/perfctrs/pdh-error-codes

No product, runner, other test or doc edits. No new test boilerplate or scope. Do
not rerun gates: Codex will independently run the approved full bounded backend
slice and frontend gates immediately on the final frozen source/test tree. Return
a COMPLETE brief stdout report of the exact changes and freeze. This is not a new
implementation task or permission question; do not spend turns exploring.
