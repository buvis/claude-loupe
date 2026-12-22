# Fix and format a file only when its project has a config for the tool

Status: processed, specced as PRD 00002. Recorded 2026-12-22.

## Idea (follow-up item of a session report, 2026-12-22)

Stop the turn-end pass of loupe from rewriting files in a project that is not formatted.

The item came from work in `buvis/claude-aegis`, not from a pasted text of the owner. The facts below were measured on 2026-12-22 with loupe 0.3.0.

- `hooks/agent_end.py`, `_fix_and_format`: for each file that an attended agent edited in the turn, loupe runs `apply_autofix` and then `apply_formatters` (`hooks/loupe/formatters.py`). An unattended session skips this (PRD 00001).
- `apply_autofix` has no config gate. For Python it always runs `ruff check --fix --force-exclude <file>`. With no project config, ruff uses the user-level config of the machine. On the machine of the owner that config selects all rules.
- `apply_formatters` uses the nearest formatter config of the project. With none, `_DEFAULT_FORMATTERS` selects ruff for Python and biome for JS and TS.
- Effect in `buvis/claude-aegis` (no ruff config, never formatted): on 2026-12-21 the pass rewrote 12 Python files that an agent had edited. About 480 lines of format changes were mixed into a security change, and a 3-way merge was necessary to remove them. The same effect was seen on 2026-12-14 in `buvis/agent-plugins`.
- The alternative "format aegis once" is large: `ruff format --check hooks` wants to rewrite most files, and `ruff check hooks` reports about 1700 findings under the user-level config. Most of them have no automatic fix.
- Hazard: the automatic fix UP045 rewrites `Optional[str]` to `str | None` in aegis `hooks/nag_sweep_fix.py`, in a signature that Python evaluates at import. That hook must run on Python 3.9, where the new line raises `TypeError`. Since aegis 0.5.0 a check that cannot be imported blocks each call.
- No plugin repo of the owner (aegis, strunk, loupe, warden, claude-plugins, git-ferry) has a ruff config.

Approaches that the session compared:

1. Opt-in by project config: run a fixer or a formatter for a file only when the project has a config for that tool.
2. Run the pass only on a file whose last committed version was clean for the tool, or on a new file.
3. A new key in `.claude/loupe.json` that turns the pass off for one project.
