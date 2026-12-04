"""Tests for the minimal packaging layer over the initial modules."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from chem_traversal import Traversal, __version__
from chem_traversal.cli import main
from chem_traversal.modules import DiscoveryConfig


class TraversalFacadeTest(unittest.TestCase):
    def test_top_level_version_and_discovery_are_directly_callable(self) -> None:
        self.assertEqual(__version__, "0.1.3")
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "water.inp").write_text("! test\n", encoding="utf-8")

            files = Traversal().discover(DiscoveryConfig(root, (".inp",)))

        self.assertEqual([item.filename for item in files], ["water.inp"])

    @patch("chem_traversal.api.SequentialBatchRunner")
    @patch("chem_traversal.api.JobPreparer")
    def test_facade_exposes_preparation_and_batch_orchestration(
        self, preparer_class, batch_runner_class
    ) -> None:
        traversal = Traversal()
        preparation_config = object()
        preflight = object()
        preparation = object()
        execution_config = object()

        self.assertIs(
            traversal.prepare_jobs(preparation_config),
            preparer_class.return_value.prepare.return_value,
        )
        preparer_class.return_value.prepare.assert_called_once_with(preparation_config)
        self.assertIs(
            traversal.run_batch(preflight, preparation, execution_config),
            batch_runner_class.return_value.run.return_value,
        )
        batch_runner_class.return_value.run.assert_called_once_with(
            preflight, preparation, execution_config
        )

    @patch("chem_traversal.api.VmdTachyonRenderer")
    @patch("chem_traversal.api.ResultParserRunner")
    @patch("chem_traversal.api.MultiwfnAnalyzer")
    @patch("chem_traversal.api.WavefunctionExporter")
    @patch("chem_traversal.api.LocalCalculationRunner")
    def test_facade_delegates_without_rewriting_module_logic(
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

        self.assertIs(
            traversal.run_local(preflight, execution_request, validator),
            runner_class.return_value.run.return_value,
        )
        runner_class.return_value.run.assert_called_once_with(
            preflight, execution_request, validator
        )
        self.assertIs(
            traversal.export_wavefunction(wavefunction_request),
            exporter_class.return_value.export.return_value,
        )
        self.assertIs(
            traversal.analyze_multiwfn(multiwfn_request),
            analyzer_class.return_value.analyze.return_value,
        )
        self.assertIs(
            traversal.parse_result(parse_request),
            parser_class.return_value.parse.return_value,
        )
        self.assertIs(
            traversal.render_vmd(visualization_request),
            renderer_class.return_value.render.return_value,
        )


class PackagedCliTest(unittest.TestCase):
    def test_version_command(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as raised:
            main(["--version"])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn("0.1.3", output.getvalue())
        self.assertIn("initial-packaged", output.getvalue())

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
            [item["relative_path"] for item in payload],
            ["a.inp", "b.inp"],
        )

    def test_missing_executable_fails_closed_and_writes_preflight_log(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            log_file = root / "preflight.log"
            error_output = io.StringIO()

            with redirect_stderr(error_output):
                exit_code = main(
                    [
                        "check-environment",
                        "orca",
                        "--executable",
                        str(root / "missing-orca"),
                        "--log",
                        str(log_file),
                    ]
                )

            self.assertEqual(exit_code, 1)
            self.assertTrue(log_file.is_file())
            self.assertIn("环境预检失败", error_output.getvalue())

    def test_prepare_jobs_command_creates_one_directory_per_input(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            inputs = root / "files"
            jobs = root / "jobs"
            inputs.mkdir()
            (inputs / "water.inp").write_text("water\n", encoding="utf-8")
            (inputs / "methane.inp").write_text("methane\n", encoding="utf-8")
            output = io.StringIO()

            with redirect_stdout(output):
                exit_code = main(
                    [
                        "prepare-jobs",
                        str(inputs),
                        "--jobs-root",
                        str(jobs),
                        "--json",
                    ]
                )

            payload = json.loads(output.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["job_count"], 2)
            self.assertTrue((jobs / "water" / "water.inp").is_file())
            self.assertTrue((jobs / "methane" / "methane.inp").is_file())
            self.assertTrue((jobs / "batch-manifest.json").is_file())

    def test_run_local_forwards_arguments_after_separator(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            input_file = root / "input.inp"
            output_file = root / "output.out"
            execution_log = root / "execution.log"
            input_file.write_text("test\n", encoding="utf-8")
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
                        input_file.name,
                        "--output",
                        output_file.name,
                        "--execution-log",
                        execution_log.name,
                        "--success-marker",
                        "PACKAGED_OK",
                        "--",
                        "-c",
                        "print('PACKAGED_OK')",
                    ]
                )

            self.assertEqual(exit_code, 0)
            self.assertIn("PACKAGED_OK", output_file.read_text(encoding="utf-8"))
            self.assertIn("计算状态：success", output.getvalue())
            self.assertTrue(execution_log.is_file())

    def test_run_local_rejects_preflight_log_that_aliases_input(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            input_file = root / "input.inp"
            input_file.write_text("original\n", encoding="utf-8")
            error_output = io.StringIO()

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
                        input_file.name,
                        "--output",
                        "output.out",
                        "--execution-log",
                        "execution.log",
                        "--preflight-log",
                        str(input_file),
                        "--",
                        "-c",
                        "print('SHOULD_NOT_RUN')",
                    ]
                )

            self.assertEqual(exit_code, 2)
            self.assertEqual(input_file.read_text(encoding="utf-8"), "original\n")
            self.assertIn("不能使用同一路径", error_output.getvalue())

    def test_run_local_rejects_preflight_backup_that_is_the_input(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            log = root / "preflight.log"
            log.write_text("previous error\n", encoding="utf-8")
            source = root / "preflight.log.back"
            source.write_text("original input\n", encoding="utf-8")

            with redirect_stderr(io.StringIO()):
                exit_code = main(
                    [
                        "run-local", "orca", "--executable", sys.executable,
                        "--workdir", str(root), "--input", source.name,
                        "--output", "output.out", "--execution-log", "execution.log",
                        "--preflight-log", str(log),
                        "--", "-c", "print('SHOULD_NOT_RUN')",
                    ]
                )

            self.assertEqual(exit_code, 2)
            self.assertEqual(source.read_text(encoding="utf-8"), "original input\n")
            self.assertEqual(log.read_text(encoding="utf-8"), "previous error\n")
            self.assertFalse((root / "output.out").exists())

    def test_run_batch_rejects_conflicting_controls_before_preparing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            inputs = root / "files"
            jobs = root / "jobs"
            inputs.mkdir()
            (inputs / "water.inp").touch()
            args = [
                "run-batch", "orca", str(inputs), "--jobs-root", str(jobs),
                "--executable", sys.executable, "--preflight-log", str(root / "preflight.log"),
            ]

            for options in (
                ["--summary", str(jobs / "batch-manifest.json")],
                ["--timeout", "nan"],
                ["--success-marker", ""],
            ):
                with self.subTest(options=options), redirect_stderr(io.StringIO()):
                    self.assertEqual(main([*args, *options]), 2)
                    self.assertFalse(jobs.exists())

    def test_run_batch_prepares_and_runs_all_inputs_sequentially(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            inputs = root / "files"
            jobs = root / "jobs"
            inputs.mkdir()
            (inputs / "b.inp").write_text("B\n", encoding="utf-8")
            (inputs / "a.inp").write_text("A\n", encoding="utf-8")
            output = io.StringIO()

            with redirect_stdout(output):
                exit_code = main(
                    [
                        "run-batch",
                        "orca",
                        str(inputs),
                        "--jobs-root",
                        str(jobs),
                        "--executable",
                        sys.executable,
                        "--success-marker",
                        "PACKAGED_OK",
                        "--",
                        "-c",
                        "import sys; print('PACKAGED_OK', sys.argv[1])",
                        "{input_name}",
                    ]
                )

            self.assertEqual(exit_code, 0)
            self.assertIn("批次状态：success", output.getvalue())
            self.assertIn("a.inp", (jobs / "a" / "a.out").read_text())
            self.assertIn("b.inp", (jobs / "b" / "b.out").read_text())
            summary = json.loads(
                (jobs / "batch-summary.json").read_text(encoding="utf-8")
            )
            self.assertEqual(summary["counts"]["success"], 2)

    def test_run_batch_rejects_preflight_log_inside_source_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            inputs = root / "files"
            jobs = root / "jobs"
            inputs.mkdir()
            source = inputs / "a.inp"
            source.write_text("original\n", encoding="utf-8")
            error_output = io.StringIO()

            with redirect_stderr(error_output):
                exit_code = main(
                    [
                        "run-batch",
                        "orca",
                        str(inputs),
                        "--jobs-root",
                        str(jobs),
                        "--executable",
                        sys.executable,
                        "--preflight-log",
                        str(source),
                    ]
                )

            self.assertEqual(exit_code, 2)
            self.assertEqual(source.read_text(encoding="utf-8"), "original\n")
            self.assertFalse(jobs.exists())
            self.assertIn("必须位于输入根目录", error_output.getvalue())


if __name__ == "__main__":
    unittest.main()
