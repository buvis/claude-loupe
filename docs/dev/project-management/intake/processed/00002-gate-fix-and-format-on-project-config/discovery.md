# Discovery: fix and format a file only when its project has a config for the tool

## Classification
Depth: standard | Date: 2026-12-22

Source: `idea.md` beside this file.

## Problem
At the end of an attended turn, loupe runs a fixer and a formatter on each file that the agent edited. It does this also in a project that has no config for the tool and was never formatted. The whole file then changes, not only the lines of the agent: 12 files and about 480 lines of noise in one security change of `buvis/claude-aegis`. One automatic fix (UP045) would also break Python 3.9 in a hook that must run there. The owner's rule for agents is to change only the lines that the task needs, and this pass breaks that rule in each repo that is not formatted.

## Requirements

### Must have
- A fixer runs on a file only when the project of the file has a config for that fixer. This applies to each tool in `AUTOFIXERS`: ruff, biome, eslint, stylelint, sqlfluff and rubocop.
- A formatter runs on a file only when the project of the file has a formatter config. The defaults for a project with no config (ruff for Python, biome for JS and TS) go away.
- The search for a config goes from the folder of the file up to the project root, as the formatter search does today (`_config_dirs`). A config outside the project, for example a user-level ruff config, does not count.
- Where a language has more than one fixer (JS and TS: biome, then eslint), the first tool that has a project config and a binary runs.
- The rule applies in the two places that call the pass: the `Stop` hook (`hooks/agent_end.py`) and the inline pass of `immediate_fix` (`hooks/analyze.py`).
- A file for which no tool runs stays byte for byte as the agent wrote it, and it adds no line to the summary.
- The fast linters and their findings do not change.
- README and CHANGELOG state the new rule and name it as a change of behavior.

### Out of scope
- To format `buvis/claude-aegis` or another repo.
- A check of the last committed version of a file ("was it clean before the edit").
- A new key in `.claude/loupe.json`.
- A change to `/loupe-check-tools`. It reports which tools resolve on the machine, not what runs in one project.
- The number of advisory findings that a fast linter reports in a project with no config.

## Constraints
- Standard library only, Python 3.11 or later (the floor of `hooks/loupe/formatters.py`).
- No new config key and no new state.
- The hooks stay fail-open: an error in the pass must not break a session.

## Codebase Context
- **Relevant code**: `hooks/loupe/formatters.py` holds `AUTOFIXERS`, `apply_autofix`, `apply_formatters`, `_resolve_formatter`, `_DEFAULT_FORMATTERS`, `_config_dirs`, and one config finder for each formatter language (`_find_python_formatter`, `_find_javascript_formatter`, `_find_css_formatter`, `_find_rust_formatter`). `apply_autofix` has no config check today.
- **Conventions**: a result record is `{"path", "step", "tool", "status"}` with the status `changed`, `unchanged`, `skipped` or `failed`. `skipped` already means "no tool or no config". `format_summary` drops the skipped records. Tests plant stub executables on an isolated `PATH` and plant config files in a temporary project (`hooks/tests/test_formatters.py`, class `FormatterTestCase`).
- **Integration points**: `hooks/agent_end.py` (`_fix_and_format`) and `hooks/analyze.py` call `apply_autofix` and `apply_formatters` and need no change when the gate is inside these two functions. Tests that expect a tool to run in a project with no config change with the rule: in `hooks/tests/test_formatters.py` the class `AutofixTests` (6 tests plant ruff, biome or eslint with no config), `test_unconfigured_python_defaults_to_ruff_format_honouring_exclude` and `test_package_json_without_prettier_key_is_not_config`; in `hooks/tests/test_hooks_inprocess.py` the tests `test_immediate_fix_runs_inline_instead_of_queuing` and `test_unattended_analyze_reports_but_never_fixes`; in `hooks/tests/test_entrypoints.py` the tests `test_stop_runs_deferred_fix_and_format_exactly_once` and `test_unattended_stop_skips_fix_and_format`. With no config, the two unattended tests would pass because of the new gate and not because of the unattended rule.

## Success Criteria
- In a project with no ruff config, `apply_autofix` and `apply_formatters` on a Python file return `skipped`, the stub tool is not called, and the bytes of the file do not change.
- With `[tool.ruff]` in `pyproject.toml`, or with `ruff.toml` or `.ruff.toml`, the two steps run with the same arguments as today (`--force-exclude` included).
- A JS file in a project with an eslint config and no biome config is fixed by eslint, also when a biome binary is on the `PATH`.
- Each of the six fixers has one test that shows "config present: runs" and "config absent: skipped".
- The full suite passes: `uv run --no-project --with pytest python -m pytest -q hooks/tests`.

## Risks
- **A project that relied on the defaults loses its formatting with no notice**: the CHANGELOG entry names the change and says how to get the old behavior (add a ruff or biome config to the project).
- **A config file name that loupe does not know**: the tool then does not run, which is the safe side. The lists of names are in one place per tool.
- **Tests that plant a tool with no config pass for the wrong reason after the change**: each such test plants the config first, and each "absent" test asserts that the stub was not called.

## Discovery Log

### Q1: What triggers this need?
**Answer**: Not asked. A pain point that came up two times: 2026-12-14 in `buvis/agent-plugins` and 2026-12-21 in `buvis/claude-aegis` (`idea.md`).

### Q2: Which approach?
**Answer**: Not asked. The session chose "opt-in by project config" and reported the choice to the owner on 2026-12-22. The owner can change it before the PRD runs. Reasons: one rule covers each repo with no file to add; the presence of the tool's config is a clear statement that the project uses the tool; there is no hidden state. Rejected: a check of the last committed version (more code, a git call and a dry run for each file, and a file with one old finding is never fixed again); a key in `.claude/loupe.json` (each repo that is not formatted needs the file, and the first session there still gets the rewrite).

### Q3: What is out of scope?
**Answer**: Not asked. Taken from the item: the format of other repos, and each mechanism of the two rejected approaches.

### Q4: How will you know this works?
**Answer**: Not asked. Behavioral tests in `hooks/tests/test_formatters.py`, in the style of the tests that are there.

### Q5: Which components does this touch?
**Answer**: Not asked. The code scan gives them: `hooks/loupe/formatters.py` and its tests, one test in `hooks/tests/test_hooks_inprocess.py`, README and CHANGELOG.

### Q6: Hard constraints and priority?
**Answer**: Not asked. Standard library only and fail-open, as the module is today. No date: the next loupe batch.
