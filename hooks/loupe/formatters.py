"""Safe autofix and config-gated formatter dispatch (Stop-queue work).

``apply_autofix`` runs the safe-only fixer for a language (ruff --fix,
biome check --write / eslint --fix, stylelint --fix, sqlfluff fix,
rubocop -a). ``apply_formatters`` runs the project's formatter with
nearest-config-wins resolution: walk up from the file to the project
root, first directory with a recognized formatter config decides. A fixer
and a formatter run only with a project config; with none, nothing runs.

Both return one result record ``{"path", "step", "tool", "status"}``
with status ``changed`` / ``unchanged`` (content compare), ``skipped``
(no tool or no config), or ``failed`` (spawn error or timeout). Exit
codes are not trusted: fixers exit nonzero whenever unfixable findings
remain, which is not a dispatch failure. Requires Python 3.11+
(tomllib), same floor the engine's ``X | Y`` annotations already set.
"""

import json
import os
import subprocess
import tomllib
from pathlib import Path

from .languages import detect_language
from .project import project_root
from .tools import resolve_tool

FORMAT_TIMEOUT_SECONDS = 30

# Language -> candidate (tool, args-before-path) fixers; first
# resolvable tool runs (Biome preferred over eslint, mirroring linters).
AUTOFIXERS = {
    # --force-exclude: ruff ignores a project's exclude/extend-exclude for
    # paths named on the command line, and this hook always names one. Without
    # it, loupe rewrites the very trees a project excluded on purpose.
    "python": (("ruff", ("check", "--fix", "--force-exclude")),),
    "javascript": (("biome", ("check", "--write")), ("eslint", ("--fix",))),
    "css": (("stylelint", ("--fix",)),),
    "sql": (("sqlfluff", ("fix",)),),
    "ruby": (("rubocop", ("-a",)),),
}

_FORMATTER_COMMANDS = {
    "prettier": ("--write",),
    "biome": ("format", "--write"),
    "ruff": ("format", "--force-exclude"),
    # black's --force-exclude takes a regex, not a bare flag, so it has no
    # equivalent here; an excluded file still reaches black.
    "black": (),
    "rustfmt": (),
}

_PRETTIER_FILES = (
    ".prettierrc",
    ".prettierrc.json",
    ".prettierrc.yml",
    ".prettierrc.yaml",
    ".prettierrc.json5",
    ".prettierrc.js",
    ".prettierrc.cjs",
    ".prettierrc.mjs",
    ".prettierrc.toml",
    "prettier.config.js",
    "prettier.config.cjs",
    "prettier.config.mjs",
)

_BIOME_FILES = ("biome.json", "biome.jsonc")

_RUSTFMT_FILES = ("rustfmt.toml", ".rustfmt.toml")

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


def apply_autofix(path, language: str, config: dict) -> dict:
    """Run the safe autofixer for ``language`` on ``path``.

    ``config`` is accepted for the hook-layer call shape; no v1 config
    key alters autofixing.
    """
    for tool, args in AUTOFIXERS.get(language, ()):
        if not _has_fixer_config(Path(path), tool):
            continue
        binary = resolve_tool(tool)
        if binary:
            return _run_step(path, "autofix", tool, binary, args)
    return _result(path, "autofix", None, "skipped")


def apply_formatters(path, config: dict) -> dict:
    """Format ``path`` with the nearest-configured project formatter.

    ``config`` is accepted for the hook-layer call shape; no v1 config
    key alters formatting.
    """
    language = detect_language(path)
    tool = _resolve_formatter(Path(path), language)
    if tool is None:
        return _result(path, "format", None, "skipped")
    binary = resolve_tool(tool)
    if binary is None:
        return _result(path, "format", tool, "skipped")
    return _run_step(path, "format", tool, binary, _FORMATTER_COMMANDS[tool])


def format_summary(results) -> str:
    """One line per file summarizing its fix/format steps."""
    by_path: dict[str, list] = {}
    for result in results:
        by_path.setdefault(result["path"], []).append(result)
    lines = []
    for path, entries in by_path.items():
        parts = [
            f"{entry['step']} {entry['tool']} ({entry['status']})"
            for entry in entries
            if entry["status"] != "skipped"
        ]
        lines.append(f"{path}: {', '.join(parts) if parts else 'nothing to do'}")
    return "\n".join(lines)


def _run_step(path, step: str, tool: str, binary: str, args) -> dict:
    target = Path(path)
    try:
        before = target.read_bytes()
    except OSError:
        return _result(path, step, tool, "failed")
    file_arg, cwd = str(path), None
    if tool == "biome":
        # biome looks for its config from its working directory, so it runs
        # from the config folder; a relative path must be made absolute first.
        file_arg = os.path.join(os.getcwd(), path)
        cwd = next(
            directory
            for directory in _config_dirs(target)
            if any((directory / name).is_file() for name in _BIOME_FILES)
        )
    try:
        subprocess.run(
            [binary, *args, file_arg],
            cwd=cwd,
            capture_output=True,
            timeout=FORMAT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return _result(path, step, tool, "failed")
    try:
        after = target.read_bytes()
    except OSError:
        return _result(path, step, tool, "failed")
    return _result(path, step, tool, "changed" if after != before else "unchanged")


def _result(path, step: str, tool, status: str) -> dict:
    return {"path": str(path), "step": step, "tool": tool, "status": status}


def _resolve_formatter(path: Path, language: str):
    """Formatter name for ``path``, nearest config first, else None."""
    finder = _CONFIG_FINDERS.get(language)
    if finder is None:
        return None
    for directory in _config_dirs(path):
        tool = finder(directory)
        if tool:
            return tool
    return None


def _config_dirs(path: Path) -> list[Path]:
    """The file's directory up to (and including) the project root."""
    start = path.resolve().parent
    root = project_root(start)
    dirs = [start]
    if start != root:
        for parent in start.parents:
            dirs.append(parent)
            if parent == root:
                break
    return dirs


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


def _pyproject_tools(directory: Path) -> dict:
    pyproject = directory / "pyproject.toml"
    if not pyproject.is_file():
        return {}
    try:
        tools = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("tool", {})
    except (OSError, ValueError):
        return {}
    return tools if isinstance(tools, dict) else {}


def _package_json(directory: Path) -> dict:
    package_json = directory / "package.json"
    if not package_json.is_file():
        return {}
    try:
        manifest = json.loads(package_json.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return manifest if isinstance(manifest, dict) else {}


def _find_python_formatter(directory: Path):
    tools = _pyproject_tools(directory)
    if "black" in tools:
        return "black"
    if "ruff" in tools:
        return "ruff"
    if any((directory / name).is_file() for name in _RUFF_FILES):
        return "ruff"
    return None


def _find_javascript_formatter(directory: Path):
    if _has_prettier_config(directory):
        return "prettier"
    if any((directory / name).is_file() for name in _BIOME_FILES):
        return "biome"
    return None


def _find_css_formatter(directory: Path):
    # Prettier is the only packaged CSS formatter; stylelint --fix is an
    # autofix, not a formatter.
    return "prettier" if _has_prettier_config(directory) else None


def _find_rust_formatter(directory: Path):
    if any((directory / name).is_file() for name in _RUSTFMT_FILES):
        return "rustfmt"
    return None


def _has_prettier_config(directory: Path) -> bool:
    if any((directory / name).is_file() for name in _PRETTIER_FILES):
        return True
    return "prettier" in _package_json(directory)


_CONFIG_FINDERS = {
    "python": _find_python_formatter,
    "javascript": _find_javascript_formatter,
    "css": _find_css_formatter,
    "rust": _find_rust_formatter,
}
