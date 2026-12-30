"""Tests for hooks/loupe/formatters.py.

Fixers and formatters are stub executables on an isolated PATH; config
files are planted per test to drive nearest-config-wins resolution.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from loupe import formatters
from loupe.formatters import apply_autofix, apply_formatters, format_summary


class FormatterTestCase(unittest.TestCase):
    """Isolated HOME/PATH plus a .git-rooted project tree."""

    def setUp(self) -> None:
        home_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(home_tmp.cleanup)
        self.home = Path(home_tmp.name)
        self.bin_dir = self.home / "bin"
        self.bin_dir.mkdir()
        env = mock.patch.dict(
            os.environ, {"HOME": home_tmp.name, "PATH": str(self.bin_dir)}
        )
        env.start()
        self.addCleanup(env.stop)

        self.project = self.home / "proj"
        (self.project / ".git").mkdir(parents=True)
        self.subdir = self.project / "pkg"
        self.subdir.mkdir()

    def _plant_target(self, name: str, directory: Path | None = None) -> Path:
        target = (directory or self.project) / name
        target.write_text("original\n", encoding="utf-8")
        return target

    def _plant_tool(
        self, name: str, mutate: bool = True, capture: Path | None = None
    ) -> None:
        lines = [f"#!{sys.executable}", "import sys"]
        if capture is not None:
            lines.append(
                f"open({str(capture)!r}, 'w')" ".write(chr(10).join(sys.argv[1:]))"
            )
        if mutate:
            lines.append("open(sys.argv[-1], 'a').write('# fixed' + chr(10))")
        stub = self.bin_dir / name
        stub.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.chmod(stub, 0o755)

    def _argv(self, capture: Path) -> list[str]:
        return capture.read_text(encoding="utf-8").splitlines()


class AutofixTests(FormatterTestCase):
    def _plant_config(
        self, name: str, content: str = "", directory: Path | None = None
    ) -> Path:
        config = (directory or self.project) / name
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(content, encoding="utf-8")
        return config

    def _assert_not_fixed(self, target: Path, language: str, capture: Path) -> None:
        before = target.read_bytes()

        result = apply_autofix(str(target), language, {})

        self.assertEqual(result["status"], "skipped")
        self.assertIsNone(result["tool"])
        self.assertFalse(capture.exists(), "fixer was called")
        self.assertEqual(target.read_bytes(), before)

    def test_python_runs_ruff_check_fix_honouring_project_exclude(self) -> None:
        self._plant_config("ruff.toml")
        capture = self.home / "argv.txt"
        self._plant_tool("ruff", capture=capture)
        target = self._plant_target("app.py")

        result = apply_autofix(str(target), "python", {})

        self.assertEqual(result["tool"], "ruff")
        self.assertEqual(result["status"], "changed")
        self.assertEqual(result["step"], "autofix")
        # --force-exclude or ruff rewrites files the project excluded, because
        # a path on the command line otherwise defeats exclude/extend-exclude.
        self.assertEqual(
            self._argv(capture), ["check", "--fix", "--force-exclude", str(target)]
        )

    def test_biome_is_preferred_over_eslint(self) -> None:
        self._plant_config("biome.json")
        self._plant_config("eslint.config.js")
        capture = self.home / "argv.txt"
        self._plant_tool("biome", capture=capture)
        self._plant_tool("eslint")
        target = self._plant_target("app.js")

        result = apply_autofix(str(target), "javascript", {})

        self.assertEqual(result["tool"], "biome")
        self.assertEqual(self._argv(capture), ["check", "--write", str(target)])

    def test_eslint_runs_when_biome_is_configured_but_not_installed(self) -> None:
        self._plant_config("biome.json", "{}")
        self._plant_config("eslint.config.js")
        capture = self.home / "argv.txt"
        self._plant_tool("eslint", capture=capture)
        target = self._plant_target("app.js")

        result = apply_autofix(str(target), "javascript", {})

        self.assertEqual(result["tool"], "eslint")
        self.assertEqual(self._argv(capture), ["--fix", str(target)])

    def test_languages_without_safe_fixers_skip(self) -> None:
        target = self._plant_target("lib.rs")
        for language in ("rust", "svelte", "markdown", "unknown"):
            with self.subTest(language=language):
                result = apply_autofix(str(target), language, {})
                self.assertEqual(result["status"], "skipped")
                self.assertIsNone(result["tool"])

    def test_absent_tool_skips(self) -> None:
        self._plant_config("ruff.toml")
        target = self._plant_target("app.py")
        result = apply_autofix(str(target), "python", {})
        self.assertEqual(result["status"], "skipped")
        self.assertIsNone(result["tool"])

    def test_no_op_run_reports_unchanged(self) -> None:
        self._plant_config("ruff.toml")
        self._plant_tool("ruff", mutate=False)
        target = self._plant_target("app.py")
        result = apply_autofix(str(target), "python", {})
        self.assertEqual(result["status"], "unchanged")

    def test_timeout_reports_failed(self) -> None:
        self._plant_config("ruff.toml")
        stub = self.bin_dir / "ruff"
        stub.write_text(
            f"#!{sys.executable}\nimport time\ntime.sleep(5)\n", encoding="utf-8"
        )
        os.chmod(stub, 0o755)
        target = self._plant_target("app.py")
        with mock.patch.object(formatters, "FORMAT_TIMEOUT_SECONDS", 0.2):
            result = apply_autofix(str(target), "python", {})
        self.assertEqual(result["status"], "failed")

    def test_missing_target_reports_failed(self) -> None:
        self._plant_config("ruff.toml")
        self._plant_tool("ruff")
        result = apply_autofix(str(self.project / "ghost.py"), "python", {})
        self.assertEqual(result["status"], "failed")

    def test_python_file_in_a_project_with_no_ruff_config_is_not_fixed(self) -> None:
        capture = self.home / "argv.txt"
        self._plant_tool("ruff", capture=capture)
        target = self._plant_target("app.py")
        cases = {
            "no files": None,
            "pyproject without ruff": "[tool.black]\nline-length = 100\n",
            "look-alike section": '[tool.rufflike]\nnote = "[tool.ruff]"\n',
            "unparseable pyproject": "[tool.ruff\nline-length = \n",
        }
        for label, pyproject in cases.items():
            with self.subTest(case=label):
                if pyproject is not None:
                    self._plant_config("pyproject.toml", pyproject)
                self._assert_not_fixed(target, "python", capture)

    def test_each_fixer_runs_only_with_its_project_config(self) -> None:
        rows = [
            ("python", "ruff", "app.py", "ruff.toml", ""),
            ("python", "ruff", "app.py", ".ruff.toml", ""),
            ("python", "ruff", "app.py", "pyproject.toml", "[tool.ruff]\n"),
            ("javascript", "biome", "app.js", "biome.json", "{}"),
            ("javascript", "eslint", "app.js", "eslint.config.js", ""),
            (
                "javascript",
                "eslint",
                "app.js",
                "package.json",
                '{"eslintConfig": {"root": true}}',
            ),
            ("css", "stylelint", "a.css", ".stylelintrc.json", "{}"),
            ("css", "stylelint", "a.css", "package.json", '{"stylelint": {}}'),
            ("sql", "sqlfluff", "q.sql", ".sqlfluff", "[sqlfluff]\n"),
            ("sql", "sqlfluff", "q.sql", "pyproject.toml", "[tool.sqlfluff]\n"),
            ("ruby", "rubocop", "a.rb", ".rubocop.yml", ""),
        ]
        for index, (language, tool, filename, config, content) in enumerate(rows):
            with self.subTest(language=language, tool=tool, config=config):
                root = self.home / f"row{index}"
                (root / ".git").mkdir(parents=True)
                capture = self.home / f"argv{index}.txt"
                self._plant_tool(tool, capture=capture)
                target = self._plant_target(filename, directory=root)

                self._assert_not_fixed(target, language, capture)

                self._plant_config(config, content, directory=root)
                result = apply_autofix(str(target), language, {})

                self.assertEqual(result["tool"], tool)
                self.assertEqual(result["status"], "changed")
                self.assertIn(str(target), self._argv(capture))

    def test_user_level_ruff_config_does_not_count_for_the_fixer(self) -> None:
        capture = self.home / "argv.txt"
        self._plant_tool("ruff", capture=capture)
        target = self._plant_target("app.py")
        self._plant_config("ruff.toml", directory=self.home)
        self._plant_config("ruff.toml", directory=self.home / ".config" / "ruff")

        self._assert_not_fixed(target, "python", capture)

        self._plant_config("ruff.toml")
        self.assertEqual(apply_autofix(str(target), "python", {})["tool"], "ruff")

    def test_eslint_fixes_when_only_eslint_has_a_project_config(self) -> None:
        biome_capture = self.home / "biome.txt"
        eslint_capture = self.home / "eslint.txt"
        self._plant_tool("biome", capture=biome_capture)
        self._plant_tool("eslint", capture=eslint_capture)
        target = self._plant_target("app.js")
        cases = {
            "key only as a value": '{"name": "eslintConfig"}',
            "unparseable package.json": '{"eslintConfig": {',
        }
        for label, package_json in cases.items():
            with self.subTest(case=label):
                self._plant_config("package.json", package_json)
                self._assert_not_fixed(target, "javascript", eslint_capture)
                self.assertFalse(biome_capture.exists(), "biome was called")

        self._plant_config("eslint.config.js")
        result = apply_autofix(str(target), "javascript", {})

        self.assertEqual(result["tool"], "eslint")
        self.assertEqual(result["status"], "changed")
        self.assertEqual(self._argv(eslint_capture), ["--fix", str(target)])
        self.assertFalse(biome_capture.exists(), "biome was called")

    def test_a_config_in_the_project_root_counts_for_a_file_in_a_subfolder(
        self,
    ) -> None:
        capture = self.home / "argv.txt"
        self._plant_tool("ruff", capture=capture)
        nested = self.subdir / "inner"
        nested.mkdir()
        target = self._plant_target("app.py", directory=nested)
        self._plant_config("ruff.toml", directory=self.project / "sibling")

        self._assert_not_fixed(target, "python", capture)

        self._plant_config("ruff.toml")
        result = apply_autofix(str(target), "python", {})

        self.assertEqual(result["tool"], "ruff")
        self.assertEqual(result["status"], "changed")
        self.assertEqual(
            self._argv(capture), ["check", "--fix", "--force-exclude", str(target)]
        )

    def test_pyproject_whose_tool_is_not_a_table_is_no_config(self) -> None:
        self._plant_config("pyproject.toml", "tool = 1\n")
        capture = self.home / "argv.txt"
        self._plant_tool("ruff", capture=capture)
        target = self._plant_target("app.py")

        self._assert_not_fixed(target, "python", capture)

        result = apply_formatters(str(target), {})
        self.assertEqual(result["status"], "skipped")
        self.assertIsNone(result["tool"])
        self.assertFalse(capture.exists(), "formatter was called")


class FormatterResolutionTests(FormatterTestCase):
    def _assert_not_formatted(self, target: Path, capture: Path) -> None:
        before = target.read_bytes()

        result = apply_formatters(str(target), {})

        self.assertEqual(result["status"], "skipped")
        self.assertIsNone(result["tool"])
        self.assertFalse(capture.exists(), "formatter was called")
        self.assertEqual(target.read_bytes(), before)

    def test_python_file_in_a_project_with_no_formatter_config_is_not_formatted(
        self,
    ) -> None:
        capture = self.home / "argv.txt"
        self._plant_tool("ruff", capture=capture)
        self._plant_tool("black", capture=capture)
        target = self._plant_target("app.py", directory=self.subdir)
        # Near misses: a config above the project root and look-alike sections.
        (self.home / "ruff.toml").write_text("", encoding="utf-8")
        (self.project / "pyproject.toml").write_text(
            '[tool.rufflike]\nnote = "[tool.ruff] [tool.black]"\n', encoding="utf-8"
        )

        self._assert_not_formatted(target, capture)

    def test_js_file_in_a_project_with_no_formatter_config_is_not_formatted(
        self,
    ) -> None:
        capture = self.home / "argv.txt"
        self._plant_tool("biome", capture=capture)
        self._plant_tool("prettier", capture=capture)
        (self.home / "biome.json").write_text("{}", encoding="utf-8")
        for filename in ("app.js", "app.jsx", "app.ts", "app.tsx"):
            with self.subTest(filename=filename):
                target = self._plant_target(filename)
                self._assert_not_formatted(target, capture)

    def test_pyproject_black_section_selects_black(self) -> None:
        (self.project / "pyproject.toml").write_text(
            "[tool.black]\nline-length = 100\n", encoding="utf-8"
        )
        capture = self.home / "argv.txt"
        self._plant_tool("black", capture=capture)
        target = self._plant_target("app.py")

        result = apply_formatters(str(target), {})

        self.assertEqual(result["tool"], "black")
        self.assertEqual(self._argv(capture), [str(target)])

    def test_pyproject_ruff_section_selects_ruff(self) -> None:
        (self.project / "pyproject.toml").write_text(
            "[tool.ruff]\nline-length = 100\n", encoding="utf-8"
        )
        capture = self.home / "argv.txt"
        self._plant_tool("ruff", capture=capture)
        target = self._plant_target("app.py")

        result = apply_formatters(str(target), {})

        self.assertEqual(result["tool"], "ruff")
        self.assertEqual(result["status"], "changed")
        self.assertEqual(result["step"], "format")
        self.assertEqual(
            self._argv(capture), ["format", "--force-exclude", str(target)]
        )

    def test_nearest_config_wins_over_project_root(self) -> None:
        (self.project / "pyproject.toml").write_text(
            "[tool.black]\n", encoding="utf-8"
        )
        (self.subdir / "ruff.toml").write_text("", encoding="utf-8")
        self._plant_tool("ruff")
        self._plant_tool("black")
        target = self._plant_target("nested.py", directory=self.subdir)

        self.assertEqual(apply_formatters(str(target), {})["tool"], "ruff")

    def test_nearest_prettier_beats_root_biome(self) -> None:
        (self.project / "biome.json").write_text("{}", encoding="utf-8")
        (self.subdir / ".prettierrc").write_text("{}", encoding="utf-8")
        capture = self.home / "argv.txt"
        self._plant_tool("prettier", capture=capture)
        self._plant_tool("biome")
        target = self._plant_target("app.js", directory=self.subdir)

        result = apply_formatters(str(target), {})

        self.assertEqual(result["tool"], "prettier")
        self.assertEqual(self._argv(capture), ["--write", str(target)])

    def test_biome_config_selects_biome_format(self) -> None:
        (self.project / "biome.json").write_text("{}", encoding="utf-8")
        capture = self.home / "argv.txt"
        self._plant_tool("biome", capture=capture)
        target = self._plant_target("app.js")

        result = apply_formatters(str(target), {})

        self.assertEqual(result["tool"], "biome")
        self.assertEqual(self._argv(capture), ["format", "--write", str(target)])

    def test_package_json_prettier_key_counts_as_config(self) -> None:
        (self.project / "package.json").write_text(
            '{"name": "x", "prettier": {"semi": false}}', encoding="utf-8"
        )
        self._plant_tool("prettier")
        target = self._plant_target("app.js")
        self.assertEqual(apply_formatters(str(target), {})["tool"], "prettier")

    def test_package_json_without_prettier_key_is_not_config(self) -> None:
        (self.project / "package.json").write_text('{"name": "x"}', encoding="utf-8")
        self._plant_tool("biome")
        target = self._plant_target("app.js")
        result = apply_formatters(str(target), {})
        self.assertEqual(result["status"], "skipped")
        self.assertIsNone(result["tool"])

    def test_css_formats_only_with_prettier_config(self) -> None:
        self._plant_tool("prettier")
        target = self._plant_target("style.css")
        self.assertEqual(apply_formatters(str(target), {})["status"], "skipped")

        (self.project / ".prettierrc").write_text("{}", encoding="utf-8")
        self.assertEqual(apply_formatters(str(target), {})["tool"], "prettier")

    def test_rust_formats_only_with_rustfmt_toml(self) -> None:
        self._plant_tool("rustfmt")
        target = self._plant_target("lib.rs")
        self.assertEqual(apply_formatters(str(target), {})["status"], "skipped")

        (self.project / "rustfmt.toml").write_text("", encoding="utf-8")
        result = apply_formatters(str(target), {})
        self.assertEqual(result["tool"], "rustfmt")
        self.assertEqual(result["status"], "changed")

    def test_markdown_never_formats(self) -> None:
        target = self._plant_target("notes.md")
        result = apply_formatters(str(target), {})
        self.assertEqual(result["status"], "skipped")
        self.assertIsNone(result["tool"])

    def test_configured_formatter_with_missing_binary_skips(self) -> None:
        (self.project / ".prettierrc").write_text("{}", encoding="utf-8")
        target = self._plant_target("app.js")
        result = apply_formatters(str(target), {})
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["tool"], "prettier")


class ToolWorkingDirectoryTests(FormatterTestCase):
    """biome looks for its config from its cwd; other tools keep the caller's."""

    def setUp(self) -> None:
        super().setUp()
        self.addCleanup(os.chdir, os.getcwd())
        self.capture = self.home / "run.json"

    def _plant_recorder(self, name: str) -> None:
        """Stub that records cwd, argv and the file its last argument reaches."""
        stub = self.bin_dir / name
        stub.write_text(
            f"#!{sys.executable}\n"
            "import json, os, sys\n"
            "record = {'cwd': os.getcwd(), 'argv': sys.argv[1:],\n"
            "          'file': os.path.realpath(sys.argv[-1])}\n"
            f"json.dump(record, open({str(self.capture)!r}, 'w'))\n"
            "open(sys.argv[-1], 'a').write('# fixed' + chr(10))\n",
            encoding="utf-8",
        )
        os.chmod(stub, 0o755)

    def _take_record(self) -> dict:
        record = json.loads(self.capture.read_text(encoding="utf-8"))
        self.capture.unlink()
        return record

    def _plant_file(self, relative: str, content: str = "{}") -> Path:
        planted = self.project / relative
        planted.parent.mkdir(parents=True, exist_ok=True)
        planted.write_text(content, encoding="utf-8")
        return planted

    def _biome_steps(self, path: str):
        yield "autofix", ["check", "--write"], apply_autofix(path, "javascript", {})
        yield "format", ["format", "--write"], apply_formatters(path, {})

    def _assert_biome_runs_from(self, target: Path, folder: Path) -> None:
        for step, flags, result in self._biome_steps(str(target)):
            with self.subTest(step=step):
                self.assertEqual(result["tool"], "biome")
                self.assertEqual(result["status"], "changed")
                record = self._take_record()
                self.assertEqual(Path(record["cwd"]), folder.resolve())
                self.assertEqual(record["argv"], [*flags, str(target)])

    def test_biome_runs_from_the_subfolder_that_holds_its_config(self) -> None:
        self._plant_recorder("biome")
        os.chdir(self.home)
        rows = [("web", "biome.json"), ("tools/ui", "biome.jsonc")]
        for folder, config in rows:
            with self.subTest(config=config):
                self._plant_file(f"{folder}/{config}")
                target = self._plant_file(f"{folder}/src/deep/app.js", "original\n")
                self._assert_biome_runs_from(target, self.project / folder)

    def test_biome_runs_from_the_nearest_exactly_named_config_folder(self) -> None:
        self._plant_recorder("biome")
        os.chdir(self.home)
        self._plant_file("biome.json")
        self._plant_file("pkg/web/biome.json")
        # Near misses between the file and its config, and a sibling's config.
        self._plant_file("pkg/web/src/biome.json.bak")
        self._plant_file("pkg/web/src/my-biome.json")
        self._plant_file("pkg/web/src/biome.jsonc.orig")
        self._plant_file("pkg/other/biome.json")
        nested = self._plant_file("pkg/web/src/app.js", "original\n")
        outside = self._plant_file("pkg/app.js", "original\n")

        self._assert_biome_runs_from(nested, self.project / "pkg" / "web")
        self._assert_biome_runs_from(outside, self.project)

    def test_relative_path_reaches_the_same_file_under_biome(self) -> None:
        self._plant_recorder("biome")
        config_dir = self._plant_file("pkg/web/biome.json").parent
        target = self._plant_file("pkg/web/src/app.js", "original\n")
        for caller in (self.project, target.parent):
            relative = os.path.relpath(target, caller)
            # Where the unadjusted relative path would land from biome's cwd.
            decoy = Path(os.path.normpath(config_dir / relative))
            decoy.parent.mkdir(parents=True, exist_ok=True)
            decoy.write_text("decoy\n", encoding="utf-8")
            os.chdir(caller)
            for step, _, result in self._biome_steps(relative):
                with self.subTest(path=relative, step=step):
                    self.assertEqual(result["status"], "changed")
                    self.assertEqual(self._take_record()["file"], str(target.resolve()))
            self.assertEqual(decoy.read_text(encoding="utf-8"), "decoy\n")

    def test_missing_relative_target_under_biome_reports_failed(self) -> None:
        self._plant_recorder("biome")
        self._plant_file("pkg/web/biome.json")
        os.chdir(self.project)

        result = apply_autofix("pkg/web/ghost.js", "javascript", {})

        self.assertEqual(result["status"], "failed")

    def test_prettier_keeps_the_callers_working_directory(self) -> None:
        self._plant_recorder("prettier")
        self._plant_recorder("biome")
        self._plant_file("biome.json")
        self._plant_file("pkg/web/.prettierrc")
        target = self._plant_file("pkg/web/src/app.js", "original\n")
        for caller in (self.home, self.project / "pkg"):
            with self.subTest(caller=caller.name):
                os.chdir(caller)

                result = apply_formatters(str(target), {})

                self.assertEqual(result["tool"], "prettier")
                record = self._take_record()
                self.assertEqual(Path(record["cwd"]), caller.resolve())
                self.assertEqual(record["argv"], ["--write", str(target)])


class FormatSummaryTests(unittest.TestCase):
    def test_one_line_per_file_grouping_steps(self) -> None:
        results = [
            {"path": "a.py", "step": "autofix", "tool": "ruff", "status": "changed"},
            {"path": "a.py", "step": "format", "tool": "ruff", "status": "unchanged"},
            {"path": "b.rs", "step": "autofix", "tool": None, "status": "skipped"},
            {"path": "b.rs", "step": "format", "tool": None, "status": "skipped"},
        ]
        summary = format_summary(results)
        lines = summary.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(
            lines[0], "a.py: autofix ruff (changed), format ruff (unchanged)"
        )
        self.assertEqual(lines[1], "b.rs: nothing to do")

    def test_empty_results_yield_empty_summary(self) -> None:
        self.assertEqual(format_summary([]), "")

    def test_failed_step_is_visible(self) -> None:
        results = [
            {"path": "q.sql", "step": "autofix", "tool": "sqlfluff", "status": "failed"}
        ]
        self.assertEqual(format_summary(results), "q.sql: autofix sqlfluff (failed)")


if __name__ == "__main__":
    unittest.main()
