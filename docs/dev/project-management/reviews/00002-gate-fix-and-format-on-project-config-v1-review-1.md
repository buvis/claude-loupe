---
prd: docs/dev/project-management/prds/wip/00002-gate-fix-and-format-on-project-config-v1.md
review: 1
date: 2026-12-24
head_sha: 697f9eef462e59511e12f146f5e099e8bb204285
codex_thread_id: 01a2a878-4bd1-7422-864b-c22babaa789b
reviewers: alice,blake,bob
agents:
  alice: available
  blake: available
  bob: available
  carl: unavailable
dispatch_rows:
  bob: f95210ed
  carl: 13a44c90
---

# Review: 00002-gate-fix-and-format-on-project-config-v1

Diff range: `a787ed9ac32b7d81a3e1f381c22cbdc5d39a2338..697f9eef462e59511e12f146f5e099e8bb204285`

codex_rung_guard: not fired

## Review Summary

Reviewed: 4 completed tasks
PRDs checked: 00002-gate-fix-and-format-on-project-config-v1.md

### Agent Status

- Alice: ✅ Available (consensus lens, legacy engine)
- Blake: ✅ Available (blind lens, PRD-only)
- Bob: ✅ Available (codex, doubt + de-slop lens, inlined prompt)
- Carl: ⚠️ Unavailable: backend copilot, model gemini-3.8-flash, exit 1 twice (first run and the one retry): `Model "gemini-3.8-flash" is not available.` No native gemini CLI is installed to fall back to. The wrapper returned 1, not 4, so he is not latched for the batch.

### Cycle notes

- Engram context pack: ok.
- Tautological-shape check: 81 test functions in 3 test files, no `[MECH]` lines.
- Fail-first replay: 21 touched tests ran, 6 failed against base, 15 passed. Its three `[MECH]` lines are absorbed in R8, R9 and R10.
- `autopilot verify` could not parse pytest's summary (it expects the pack's own PASS/FAIL/SKIP/EXIT line), so it wrote no `last-verification.json`. The counts below are read from its log of the run at the reviewed HEAD (exit 0).
- R7 (Bob's VERIFY item) is not queued: command shape. It names a replay worktree that no longer exists. Alice ran the same check: the subtests do fail against the base code, and the replay counts only the parent test.
- Orchestrator check of R1 against the Biome docs: the CLI looks for its config from the working directory upward, not from the file. So a config that sits only in a subfolder passes the gate, while Biome started from the repo root does not see it. ESLint 9 also looks from the working directory, ESLint 10 from the file.

## Consolidated Findings

| Ref | Consensus | Severity | Issue | File | Task | Found By |
|-----|-----------|----------|-------|------|------|----------|
| R1 | [2/3] | 🟡 | The gate accepts a config in the file's own folder, but `_run_step` sets no `cwd`. A tool that resolves config from the working directory (possibly biome or eslint 9; unverified, neither is installed and Context7 was not available) could ignore a nested config and, for biome, rewrite with defaults. The invocation predates this PRD, which keeps the arguments unchanged, so check it as a follow-up. | hooks/loupe/formatters.py:148 | 1 | ALICE, BLAKE |
| R2 | [2/3] | ⚪ | Stale comment: "CSS has no unconfigured default" implies other languages still have one, but `_DEFAULT_FORMATTERS` is gone and none does. Drop that clause. | hooks/loupe/formatters.py:247 | 2 | ALICE, BLAKE |
| R3 | [1/3] | 🟡 | The ESLint fallback test now skips Biome because its config is absent. It no longer exercises fallback when Biome is configured but its binary is missing. Plant both configs and install only the ESLint stub. | hooks/tests/test_formatters.py:112 | 1 | BOB |
| R4 | [1/3] | 🟡 | No test covers a valid non-object `package.json`. Add `["eslintConfig"]` to the negative cases to prove that array membership cannot enable ESLint. | hooks/tests/test_formatters.py:234 | 1 | BOB |
| R5 | [1/3] | 🟡 | `_plant_config` returns a path that no caller uses. Remove the return statement and change the annotation to `None`. | hooks/tests/test_formatters.py:64 | 1 | BOB |
| R6 | [1/3] | 🟡 | `_assert_not_fixed` and `_assert_not_formatted` duplicate four assertions. Move those assertions into one `FormatterTestCase` helper while retaining the separate operation calls. | hooks/tests/test_formatters.py:288 | general | BOB |
| R7 | [1/3] | 🟡 | The replay reports that `test_each_fixer_runs_only_with_its_project_config` passes against the ungated implementation. Run `python -m unittest discover -s hooks/tests -p test_formatters.py -k test_each_fixer_runs_only_with_its_project_config -v` on the replay worktree and inspect all 11 subtest outcomes. | hooks/tests/test_formatters.py:179 | 1 | BOB |
| R8 | [1/3] | 🟡 | Two entrypoint tests pass against the previous implementation. Task 3 explicitly preserves their assertions and adds configuration to retain their existing purpose. | hooks/tests/test_entrypoints.py:221 | 3 | BOB, mech-check |
| R9 | [1/3] | 🟡 | Two in-process hook tests pass against the previous implementation. Task 3 explicitly requires fixture-only changes to preserve existing behavior. | hooks/tests/test_hooks_inprocess.py:274 | 3 | BOB, mech-check |
| R10 | [1/3] | 🟡 | The replay reports ten additional formatter tests passing against the previous implementation. The PRD requires preserving configured behavior and existing fixer assertions, so forcing these tests to fail would conflict with that requirement. | hooks/tests/test_formatters.py:82 | general | BOB, mech-check |
| R11 | [1/3] | ⚪ | PRD gap: `/loupe-check-tools` still says it lists the autofixer loupe "would use" and marks it ok, even in a project with no config where that fixer never runs | commands/loupe-check-tools.md:16 | general | BLAKE |
| R12 | [1/3] | ⚪ | PRD gap (entry matches the mandated text): the "Before" sentence names only Python and JS/TS with ruff or biome, but the new gate also stops eslint, stylelint, sqlfluff and rubocop fixes that needed no config, so CSS, SQL and Ruby users are not told how to restore them | CHANGELOG.md:12 | 5 | BLAKE |
| R13 | [1/3] | ⚪ | A scalar such as `tool.ruff = false` satisfies the membership check despite lacking a Ruff table. The PRD explicitly prescribes key membership, so stricter validation requires a contract change. | hooks/loupe/formatters.py:197 | general | BOB |

## Alice

Findings: R1, R2. She ran HEAD's `test_formatters.py` against the `a787ed9` code: the subtests of `test_each_fixer_runs_only_with_its_project_config` and `test_eslint_fixes_when_only_eslint_has_a_project_config` fail there, and the tests that only gained a planted config pass there, as the PRD intends.

R1: pass
R2: pass
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

## Blake

Blind, PRD-only. Findings: R1, R2, R11, R12.

B1: pass
B2: pass
B3: pass
B4: pass
B5: pass
B6: pass
B7: pass
B8: pass
B9: pass
B10: pass
B11: pass
B12: pass
B13: pass
B14: pass
B15: pass
B16: pass
B17: pass
B18: pass
B19: pass

## Bob

Doubt + de-slop lens (codex, static). FIX: R3, R4, R5, R6. VERIFY: R7. KNOWN: R8, R9, R10, R13.

R1: fail
R2: fail
R3: pass
R4: pass
R6: pass
R7: pass
R8: pass
R9: pass
R10: pass
R11: pass
R12: pass
R13: pass

D1: pass
D2: pass
D3: pass
D4: pass
D5: pass

Verdict: 13 findings
Tests: 321 passed, 0 failed, 0 skipped (suite run this cycle)
