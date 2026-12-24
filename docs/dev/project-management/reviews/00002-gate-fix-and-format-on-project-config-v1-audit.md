# Decision Audit Log: 00002-gate-fix-and-format-on-project-config-v1

PRD: `00002-gate-fix-and-format-on-project-config-v1.md`
Started: 2026-12-24T14:49:30Z
Completed: 2026-12-24T14:49:30Z
Autonomous: 6  |  Deferred: 0  |  Doubts: 0

### [autonomous] 2026-12-24T14:49:30Z

**Decision**: The gate accepts a config in the file's own folder, but `_run_step` sets no `cwd`. A tool that resolves config from the working directory (possibly biome or eslint 9; unverified, neither is installed and Context7 was not available) could ignore a nested config and, for biome, rewrite with defaults. The invocation predates this PRD, which keeps the arguments unchanged, so check it as a follow-up.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-24T14:49:30Z

**Decision**: Stale comment: "CSS has no unconfigured default" implies other languages still have one, but `_DEFAULT_FORMATTERS` is gone and none does. Drop that clause.

**Choice**: auto-fixed

**Rationale**: fixed by review-close

### [autonomous] 2026-12-24T14:49:30Z

**Decision**: Biome runs from the caller's working directory, so a biome.json in a subfolder passes the gate but is not read

**Choice**: auto-fix in the tail sweep, for biome only (task 5)

**Rationale**: Confirmed in the Biome docs. Both Alice and Blake raised it. Other tools keep their working directory because prettier reads .prettierignore from it

### [autonomous] 2026-12-24T14:49:30Z

**Decision**: Stale comment about an unconfigured CSS default in _find_css_formatter

**Choice**: auto-fix in the tail sweep (task 5)

**Rationale**: Two reviewers, mechanical comment fix

### [autonomous] 2026-12-24T14:49:30Z

**Decision**: Findings R3 to R13 of review cycle 1 (11 single-voice medium and low findings)

**Choice**: discarded, each with its reason in the reviews ledger

**Rationale**: Single-voice medium and low findings are discarded by the review gate. R11 (check-tools text) and R3 (biome-missing fallback test) are worth a follow-up

### [autonomous] 2026-12-24T14:49:30Z

**Decision**: Reviewer Carl unavailable: copilot rejects the pinned model gemini-3.8-flash, and gemini-run.sh returns 1 instead of 4 because the error text changed

**Choice**: continued with Alice, Blake and Bob, not latched for the batch

**Rationale**: One failed optional reviewer does not block a cycle. The model pin and the error pattern in the autopilot plugin need an update
