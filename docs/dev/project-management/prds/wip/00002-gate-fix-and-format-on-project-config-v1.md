---
design: skip
default_model: sonnet
model_tier_rationale: transcription - the tables and the two function bodies are given; watch the edits to existing tests (each plants a config first, none is deleted without its named replacement)
---

# Fix and format a file only when its project has a config for the tool

Source: docs/dev/project-management/intake/processed/00002-gate-fix-and-format-on-project-config/discovery.md
Scope: repo

## Overview

### Problem Statement
At the end of an attended turn, loupe runs a fixer and a formatter on each file that the agent edited. It does this also in a project that has no config for the tool and was never formatted: `apply_autofix` has no config check, and `apply_formatters` falls back to ruff for Python and to biome for JS and TS. The whole file then changes, not only the lines of the agent. In `buvis/claude-aegis` the pass rewrote 12 files (about 480 lines) inside one security change, and one automatic fix would have broken Python 3.9 in a hook that must run there.

### Target Users
A person who uses loupe in a repo that is not formatted, and an agent that must change only the lines that its task needs.

### Success Metrics
- In a project with no config for the tool, the fix step and the format step return `skipped`, the tool is not called, and the bytes of the file do not change. Test filter: `pytest -q hooks/tests/test_formatters.py -k "no_ruff_config or no_formatter_config or only_with_its_project_config or user_level"`.
- With a project config, each step runs with the same arguments as before this PRD. Test filter: `pytest -q hooks/tests/test_formatters.py -k "honouring_project_exclude or pyproject_ruff_section"`.
- The four hook-level tests that prove the turn-end pass and the unattended rule still prove them. Test filter: `pytest -q hooks/tests/test_hooks_inprocess.py hooks/tests/test_entrypoints.py -k "immediate_fix or unattended or deferred_fix"`.

## Functional Decomposition

### Capability: Config-gated fix and format
A tool changes a file only when the project of the file states, with a config, that it uses the tool.

#### Feature: Fixer gate
- **Description**: `apply_autofix` runs a fixer only when the project has a config for that fixer.
- **Inputs**: the path of the file, its language, the `AUTOFIXERS` candidates of the language, the folders from the file up to the project root (`_config_dirs`).
- **Outputs**: the result record `{"path", "step", "tool", "status"}` as today. With no candidate that has a config and a binary: `tool` is `None` and `status` is `skipped`.
- **Behavior**: new module-level tables and one new function in `hooks/loupe/formatters.py`:

  ```python
  _RUFF_FILES = ("ruff.toml", ".ruff.toml")
  _ESLINT_FILES = (
      "eslint.config.js", "eslint.config.mjs", "eslint.config.cjs",
      "eslint.config.ts", "eslint.config.mts", "eslint.config.cts",
      ".eslintrc", ".eslintrc.js", ".eslintrc.cjs", ".eslintrc.json",
      ".eslintrc.yml", ".eslintrc.yaml",
  )
  _STYLELINT_FILES = (
      ".stylelintrc", ".stylelintrc.json", ".stylelintrc.yml", ".stylelintrc.yaml",
      ".stylelintrc.js", ".stylelintrc.cjs", ".stylelintrc.mjs",
      "stylelint.config.js", "stylelint.config.cjs", "stylelint.config.mjs",
  )
  # Fixer -> (config file names, [tool.<name>] table of pyproject.toml, package.json key).
  _FIXER_CONFIGS = {
      "ruff": (_RUFF_FILES, "ruff", None),
      "biome": (_BIOME_FILES, None, None),
      "eslint": (_ESLINT_FILES, None, "eslintConfig"),
      "stylelint": (_STYLELINT_FILES, None, "stylelint"),
      "sqlfluff": ((".sqlfluff",), "sqlfluff", None),
      "rubocop": ((".rubocop.yml",), None, None),
  }


  def _has_fixer_config(path: Path, tool: str) -> bool:
      """True when a folder from the file up to the project root configures ``tool``."""
      files, pyproject_table, package_key = _FIXER_CONFIGS[tool]
      for directory in _config_dirs(path):
          if any((directory / name).is_file() for name in files):
              return True
          if pyproject_table and pyproject_table in _pyproject_tools(directory):
              return True
          if package_key and package_key in _package_json(directory):
              return True
      return False
  ```

  `_pyproject_tools(directory) -> dict` returns the `tool` table of `pyproject.toml` in that folder, or `{}` when the file is missing or cannot be parsed; it is the parsing that `_find_python_formatter` does today, moved into a function that both use. `_package_json(directory) -> dict` returns the object of `package.json` in that folder, or `{}` when the file is missing, cannot be parsed or is not an object; it is the parsing of `_has_prettier_config`, moved in the same way. The loop of `apply_autofix` becomes:

  ```python
  for tool, args in AUTOFIXERS.get(language, ()):
      if not _has_fixer_config(Path(path), tool):
          continue
      binary = resolve_tool(tool)
      if binary:
          return _run_step(path, "autofix", tool, binary, args)
  return _result(path, "autofix", None, "skipped")
  ```

  Each key of `AUTOFIXERS` candidates must be a key of `_FIXER_CONFIGS`. A config outside the project root (a user-level ruff config) does not count, because `_config_dirs` stops at the project root.

#### Feature: No formatter without a config
- **Description**: `apply_formatters` formats only with a formatter that the project configures; the defaults for a project with no config go away.
- **Inputs**: the path of the file and the config finders that exist (`_CONFIG_FINDERS`).
- **Outputs**: with no formatter config from the file up to the project root: `tool` is `None` and `status` is `skipped`, for each language.
- **Behavior**: delete `_DEFAULT_FORMATTERS` and its comment. The last line of `_resolve_formatter` becomes `return None`. `_find_python_formatter` uses `_pyproject_tools` and `_RUFF_FILES`; its results do not change (black before ruff in one `pyproject.toml`).

#### Feature: Documents state the rule
- **Description**: the module docstring, the README and the CHANGELOG say when loupe fixes and formats.
- **Inputs**: none.
- **Outputs**: text.
- **Behavior**: (1) The docstring of `hooks/loupe/formatters.py` no longer says "JS-TS falls back to Biome and Python to Ruff"; it says that a fixer and a formatter run only with a project config. (2) `README.md`, below the config table: "Autofix and formatting run on a file only when its project has a config for the tool, between the folder of the file and the project root: ruff (`ruff.toml`, `.ruff.toml` or `[tool.ruff]` in `pyproject.toml`), biome, eslint, stylelint, sqlfluff, rubocop, black, prettier, rustfmt. A user-level config does not count. With no config, loupe reports findings and leaves the file as it is." (3) `CHANGELOG.md`, `[Unreleased]`, `### Changed`: "**loupe**: autofix and formatting now run on a file only when its project has a config for the tool. Before, a Python or JS/TS file in a project with no config was fixed and formatted with the defaults of ruff or biome, which rewrote files in a project that is not formatted. To get the old behavior in a project, add a `ruff.toml` or a `biome.json` to it."

## Structural Decomposition

### Repository Structure

```
hooks/loupe/formatters.py            # Maps to: Fixer gate, No formatter without a config
hooks/tests/test_formatters.py       # Maps to: tests of the two features
hooks/tests/test_hooks_inprocess.py  # Maps to: two tests plant a ruff config
hooks/tests/test_entrypoints.py      # Maps to: two tests plant a ruff config
README.md                            # Maps to: Documents state the rule
CHANGELOG.md                         # Maps to: Documents state the rule
```

### Module: hooks/loupe/formatters.py
- **Maps to capability**: Config-gated fix and format
- **Responsibility**: decide for one file which fixer and which formatter run, and run them.
- **Exports**:
  - `apply_autofix()` - same signature and result record; now gated by `_has_fixer_config`
  - `apply_formatters()` - same signature and result record; no default formatter
- **New symbols**: `_RUFF_FILES`, `_ESLINT_FILES`, `_STYLELINT_FILES`, `_FIXER_CONFIGS`, `_has_fixer_config`, `_pyproject_tools`, `_package_json`

### Module: hooks/tests
- **Maps to capability**: Config-gated fix and format
- **Responsibility**: prove the gate for each fixer and each formatter language, and keep the hook-level tests meaningful.
- **Exports**: none
- **New symbols**: `test_python_file_in_a_project_with_no_ruff_config_is_not_fixed`, `test_each_fixer_runs_only_with_its_project_config`, `test_user_level_ruff_config_does_not_count_for_the_fixer`, `test_eslint_fixes_when_only_eslint_has_a_project_config`, `test_a_config_in_the_project_root_counts_for_a_file_in_a_subfolder`, `test_python_file_in_a_project_with_no_formatter_config_is_not_formatted`, `test_js_file_in_a_project_with_no_formatter_config_is_not_formatted`

## Dependency Graph

### Foundation Layer (Phase 0)
No dependencies - built first.

- **hooks/loupe/formatters.py**: the gate and the removal of the defaults.

### Core Layer (Phase 1)
- **hooks/tests**: Depends on [hooks/loupe/formatters.py]

### Integration Layer (Phase 2)
- **README.md, CHANGELOG.md**: Depends on [hooks/loupe/formatters.py]

## Implementation Phases

### Phase 0: Foundation
**Goal**: the gate is in the code, with the tests of `hooks/tests/test_formatters.py`.

**Tasks**:
- [ ] Add the tests of the fixer gate to `AutofixTests` in `hooks/tests/test_formatters.py`, then add `_RUFF_FILES`, `_ESLINT_FILES`, `_STYLELINT_FILES`, `_FIXER_CONFIGS`, `_pyproject_tools`, `_package_json` and `_has_fixer_config` to `hooks/loupe/formatters.py` and change the loop of `apply_autofix` as given in "Fixer gate" (no deps) - Acceptance: `uv run --no-project --with pytest python -m pytest -q hooks/tests/test_formatters.py -k "no_ruff_config or only_with_its_project_config or user_level or only_eslint or in_a_subfolder"` passes. `test_each_fixer_runs_only_with_its_project_config` has one subtest for each row of "Fixer configs under test" below; each subtest asserts `skipped` and "stub not called" with no config, then the tool name with the config.
- [ ] In the same class, plant a project config before the call in each test that expects a fixer to run or to fail: `test_python_runs_ruff_check_fix_honouring_project_exclude`, `test_no_op_run_reports_unchanged`, `test_timeout_reports_failed`, `test_missing_target_reports_failed` and `test_absent_tool_skips` plant `ruff.toml` in the project root; `test_biome_is_preferred_over_eslint` plants `biome.json` and `eslint.config.js`; `test_eslint_runs_when_biome_is_absent` plants `eslint.config.js`. Change no assertion of these tests. Premise: `rg -c "def test_" hooks/tests/test_formatters.py` printed 23 before this PRD; if a named test is missing, skip it and report (depends on: the task above) - Acceptance: `uv run --no-project --with pytest python -m pytest -q hooks/tests/test_formatters.py -k AutofixTests` passes.
- [ ] Delete `_DEFAULT_FORMATTERS`, make `_resolve_formatter` return `None` with no config, and make `_find_python_formatter` use `_pyproject_tools` and `_RUFF_FILES`. In `FormatterResolutionTests`: replace `test_unconfigured_python_defaults_to_ruff_format_honouring_exclude` with `test_python_file_in_a_project_with_no_formatter_config_is_not_formatted` (status `skipped`, tool `None`, stub not called, bytes equal); move its argv assertion `["format", "--force-exclude", str(target)]` into `test_pyproject_ruff_section_selects_ruff`; add `test_js_file_in_a_project_with_no_formatter_config_is_not_formatted`; in `test_package_json_without_prettier_key_is_not_config` assert status `skipped` and remove the comment about the default (depends on: the first task) - Acceptance: `uv run --no-project --with pytest python -m pytest -q hooks/tests/test_formatters.py` passes, and `rg -c "_DEFAULT_FORMATTERS" hooks/loupe/formatters.py` prints nothing.

**Exit Criteria**: `hooks/tests/test_formatters.py` passes.

### Phase 1: Core
**Goal**: the hook-level tests still prove their rule.

**Tasks**:
- [ ] In `hooks/tests/test_hooks_inprocess.py`, write an empty `ruff.toml` into `self.project` at the start of `test_immediate_fix_runs_inline_instead_of_queuing` and of `test_unattended_analyze_reports_but_never_fixes`. In `hooks/tests/test_entrypoints.py`, do the same in `test_stop_runs_deferred_fix_and_format_exactly_once` and in `test_unattended_stop_skips_fix_and_format`. Change no assertion. Reason for the two unattended tests: with no config they would pass because of the new gate, not because of the unattended rule. Premise: each of the four names is found by `rg -n "def <name>" hooks/tests`; a name that is not found is skipped and reported (depends on: Phase 0) - Acceptance: `uv run --no-project --with pytest python -m pytest -q hooks/tests/test_hooks_inprocess.py hooks/tests/test_entrypoints.py -k "immediate_fix or unattended or deferred_fix"` passes.

**Exit Criteria**: the four tests pass with a ruff config in the project.

### Phase 2: Integration
**Goal**: the documents state the rule.

**Tasks**:
- [ ] Change the docstring of `hooks/loupe/formatters.py`, `README.md` and `CHANGELOG.md` as given in "Documents state the rule" (depends on: Phase 0) - Acceptance: `rg -c "falls back to Biome" hooks/loupe/formatters.py` prints nothing; `rg -c "only when its project has a config" README.md CHANGELOG.md` prints one line for each of the two files.

**Exit Criteria**: `uv run --no-project --with pytest python -m pytest -q hooks/tests` passes.

## Test Strategy

### Critical Scenarios
- **Happy path**: `ruff.toml` in the project root, a Python file in a subfolder, a ruff stub on the `PATH` → Expected: `apply_autofix` returns tool `ruff` and status `changed` with the arguments `check --fix --force-exclude <file>`.
- **Edge case**: a ruff stub on the `PATH`, no config in the project, a `ruff.toml` in the parent folder of the project root (the test `HOME`) → Expected: status `skipped`, the stub is not called, the bytes of the file are equal.
- **Edge case**: biome and eslint stubs on the `PATH`, only `eslint.config.js` in the project → Expected: tool `eslint`.
- **Error case**: `pyproject.toml` that is not valid TOML, no other config → Expected: status `skipped` and no exception.

### Fixer configs under test
Each row is one subtest of `test_each_fixer_runs_only_with_its_project_config`: language, tool, the planted config.

| Language | Tool | Config |
|---|---|---|
| python | ruff | `ruff.toml` |
| python | ruff | `.ruff.toml` |
| python | ruff | `pyproject.toml` with `[tool.ruff]` |
| javascript | biome | `biome.json` |
| javascript | eslint | `eslint.config.js` |
| javascript | eslint | `package.json` with the key `eslintConfig` (unverified library claim) |
| css | stylelint | `.stylelintrc.json` |
| css | stylelint | `package.json` with the key `stylelint` |
| sql | sqlfluff | `.sqlfluff` |
| sql | sqlfluff | `pyproject.toml` with `[tool.sqlfluff]` |
| ruby | rubocop | `.rubocop.yml` |

## Risks

- **A project that relied on the defaults loses its formatting with no notice**: the CHANGELOG entry names the change and says how to get the old behavior.
- **A config file name that the tables do not hold**: the tool does not run, which is the safe side. Each list is in one place.
- **A changed test passes for the wrong reason**: each test that expects a tool to run plants the config first, and each "no config" test asserts that the stub was not called.
