# Project Capsule: claude-loupe

Generated: 2026-12-24

## Key Invariants
- loupe runs inside other projects: a change it makes to a user's file must be one the project asked for.
- `_config_dirs` stops at the project root, so user-level tool configs never count.
- Attended turns fix and format at Stop; unattended sessions only report.
- Step result record is `{path, step, tool, status}`; exit codes of tools are not trusted, content is compared.

## Active Work

### Batch 202612241521
- [x] 00002-gate-fix-and-format-on-project-config-v1.md (1 cycle)

Observations: biome finds its config from the working directory, not from the file. Reviewer Carl failed: copilot rejects the pinned model gemini-3.8-flash.

## Related context
Only hits are PRD 00002 itself (repo and portfolio). Topic: the PRD title. Portfolio index is partly stale (`engram status` exit 1: code stale=268, prd stale=66).

## GitHub State
No open issues or PRs, only master, no releases listed by `gh` (a `release v0.3.0` commit exists). CodeQL on master green (2026-12-22).

## Project Health
CI green, no open work beyond the wip PRD.
