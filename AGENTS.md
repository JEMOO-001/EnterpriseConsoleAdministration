# Project instructions

Read `docs/ai-guidance/Development-Instructions.md` and applicable sections of
`docs/ai-guidance/Security-Checks.md` before changing code.
Read `DESIGN.md` before changing UI; its tokens document the current visual system.

Product specification: `docs/Data About Idea/portal-console-full-spec.md`.
The specification describes the target system; it does not mean all features are
implemented. Preserve the scope: administration and monitoring of the entire
ArcGIS Enterprise 11.4 environment.

## lean-ctx

Prefer lean-ctx MCP tools over native equivalents. Route shell commands through
`ctx_shell`, file reads through `ctx_read`, and searches through `ctx_search`.
Full rules: `C:/Users/RTX/.codex/LEAN-CTX.md`.
