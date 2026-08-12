"""Tests for the public facade, packaged CLI, and standalone zip application."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from chem_traversal import Traversal, __version__
from chem_traversal.interfaces.cli import main
from chem_traversal.modules import DiscoveryConfig


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class TraversalFacadeTest(unittest.TestCase):
    def test_top_level_version_and_discovery_are_directly_callable(self) -> None:
        self.assertEqual(__version__, "0.2.0a2.dev1")
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "water.inp").write_text("! test\n", encoding="utf-8")

            files = Traversal().discover(DiscoveryConfig(root, (".inp",)))

        self.assertEqual([item.filename for item in files], ["water.inp"])

    @patch("chem_traversal.api.PrototypeWorkflow")
    def test_facade_runs_current_workflow(self, workflow_class) -> None:
        config = object()

        result = Traversal().run(config)

        self.assertIs(result, workflow_class.return_value.run.return_value)
        workflow_class.return_value.run.assert_called_once_with(config)

    @patch("chem_traversal.api.VmdTachyonRenderer")
    @patch("chem_traversal.api.ResultParserRunner")
    @patch("chem_traversal.api.MultiwfnAnalyzer")
    @patch("chem_traversal.api.WavefunctionExporter")
    @patch("chem_traversal.api.LocalCalculationRunner")
    def test_facade_preserves_direct_legacy_module_calls(
        self,
        runner_class,
        exporter_class,
        analyzer_class,
        parser_class,
        renderer_class,
    ) -> None:
        traversal = Traversal()
        preflight = object()
        execution_request = object()
        validator = object()
        wavefunction_request = object()
        multiwfn_request = object()
        parse_request = object()
        visualization_request = object()

        traversal.run_local(preflight, execution_request, validator)
        runner_class.return_value.run.assert_called_once_with(
            preflight, execution_request, validator
        )
        traversal.export_wavefunction(wavefunction_request)
        exporter_class.return_value.export.assert_called_once_with(
            wavefunction_request, None
        )
        traversal.analyze_multiwfn(multiwfn_request)
        analyzer_class.return_value.analyze.assert_called_once_with(multiwfn_request)
        traversal.parse_result(parse_request)
        parser_class.return_value.parse.assert_called_once_with(parse_request)
        traversal.render_vmd(visualization_request)
        renderer_class.return_value.render.assert_called_once_with(visualization_request)


class PackagedCliTest(unittest.TestCase):
    def test_version_command(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as raised:
            main(["--version"])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn("0.2.0a2.dev1", output.getvalue())
        self.assertIn("prototype-1", output.getvalue())

    def test_discover_json_command(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "b.inp").write_text("B\n", encoding="utf-8")
            (root / "a.inp").write_text("A\n", encoding="utf-8")
            output = io.StringIO()

            with redirect_stdout(output):
                exit_code = main(
                    ["discover", str(root), "--extension", ".inp", "--json"]
                )

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(
            [item["relative_path"] for item in payload], ["a.inp", "b.inp"]
        )

    def test_run_local_requires_explicit_validation_policy(self) -> None:
        error_output = io.StringIO()
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "input.inp").write_text("test\n", encoding="utf-8")
            with redirect_stderr(error_output):
                exit_code = main(
                    [
                        "run-local",
                        "orca",
                        "--executable",
                        sys.executable,
                        "--workdir",
                        str(root),
                        "--input",
                        "input.inp",
                        "--output",
                        "output.out",
                        "--execution-log",
                        "execution.log",
                    ]
                )

        self.assertEqual(exit_code, 2)
        self.assertIn("必须提供 --success-marker", error_output.getvalue())

    def test_run_local_forwards_arguments_after_separator(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "input.inp").write_text("test\n", encoding="utf-8")
            output = io.StringIO()

            with redirect_stdout(output):
                exit_code = main(
                    [
                        "run-local",
                        "orca",
                        "--executable",
                        sys.executable,
                        "--workdir",
                        str(root),
                        "--input",
                        "input.inp",
                        "--output",
                        "output.out",
                        "--execution-log",
                        "execution.log",
                        "--success-marker",
                        "PACKAGED_OK",
                        "--",
                        "-c",
                        "print('PACKAGED_OK')",
                    ]
                )

            self.assertEqual(exit_code, 0)
            self.assertIn(
                "PACKAGED_OK", (root / "output.out").read_text(encoding="utf-8")
            )
            self.assertIn("计算状态：success", output.getvalue())
            self.assertTrue((root / "execution.log").is_file())


class StandaloneZipappTest(unittest.TestCase):
    def test_built_zipapp_preserves_version_and_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            archive = Path(temporary_directory) / "chem-traversal.pyz"
            build = subprocess.run(
                [
                    sys.executable,
                    str(PROJECT_ROOT / "scripts" / "build_standalone.py"),
                    "--output",
                    str(archive),
                ],
                cwd=PROJECT_ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            self.assertTrue(archive.is_file())

            version = subprocess.run(
                [sys.executable, str(archive), "--version"],
                check=False,
                capture_output=True,
                text=True,
            )
            invalid = subprocess.run(
                [sys.executable, str(archive)],
                check=False,
                capture_output=True,
                text=True,
            )
            jobs = Path(temporary_directory) / "jobs"
            jobs.mkdir()
            (jobs / "water.inp").write_text("! test\n", encoding="utf-8")
            dry_run = subprocess.run(
                [
                    sys.executable,
                    str(archive),
                    "prototype",
                    "--root",
                    str(jobs),
                    "--extension",
                    ".inp",
                    "--software",
                    "orca",
                    "--executable",
                    sys.executable,
                ],
                check=False,
                capture_output=True,
                text=True,
            )

        self.assertEqual(version.returncode, 0, version.stderr)
        self.assertIn("0.2.0a2.dev1", version.stdout)
        self.assertEqual(invalid.returncode, 2)
        self.assertEqual(dry_run.returncode, 0, dry_run.stderr)
        self.assertIn("工作流状态：planned", dry_run.stdout)


if __name__ == "__main__":
    unittest.main()
