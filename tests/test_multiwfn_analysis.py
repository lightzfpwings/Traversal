import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chem_traversal.modules import (
    MultiwfnAnalyzer,
    MultiwfnAnalysisRequest,
    MultiwfnAnalysisStatus,
    MultiwfnCommandContext,
    MultiwfnCommands,
    UserCommandProvider,
    WavefunctionExportResult,
    WavefunctionExportStatus,
    WavefunctionFormat,
)


class MultiwfnAnalyzerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.wavefunction = self.root / "water.wfx"
        self.wavefunction.write_text(
            "<Number of Nuclei>\n3\n", encoding="utf-8"
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def _export(self, successful: bool = True) -> WavefunctionExportResult:
        return WavefunctionExportResult(
            status=(
                WavefunctionExportStatus.SUCCESS
                if successful
                else WavefunctionExportStatus.PROCESS_FAILED
            ),
            wavefunction_format=WavefunctionFormat.WFX,
            source_file=self.root / "water.gbw",
            output_file=self.wavefunction,
            log_file=self.root / "water.export.log",
            command=("orca_2aim", "water"),
            return_code=0 if successful else 1,
            message="模拟导出",
            duration_seconds=1.0,
        )

    def _program(self, body: str) -> Path:
        program = self.root / "Multiwfn"
        program.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        program.chmod(0o755)
        return program

    def test_passes_user_commands_and_writes_log_and_json_summary(self) -> None:
        program = self._program(
            "cat > received.in\n"
            "echo 'atom,charge' > charges.csv\n"
            "echo '1,-0.5' >> charges.csv\n"
            "echo 'ANALYSIS FINISHED'"
        )
        request = MultiwfnAnalysisRequest(
            export_result=self._export(),
            executable=program,
            command_provider=UserCommandProvider(("7", "1", "0", "q")),
            work_directory=self.root / "analysis",
            log_file=Path("multiwfn.log"),
            expected_output_files=(Path("charges.csv"),),
            success_markers=("ANALYSIS FINISHED",),
        )

        result = MultiwfnAnalyzer().analyze(request)

        self.assertTrue(result.successful)
        self.assertEqual(
            (request.work_directory / "received.in").read_text(encoding="utf-8"),
            "7\n1\n0\nq\n",
        )
        self.assertTrue(result.command_file.is_file())
        self.assertIn(
            "ANALYSIS FINISHED", result.log_file.read_text(encoding="utf-8")
        )
        summary = json.loads(result.summary_file.read_text(encoding="utf-8"))
        self.assertEqual(summary["status"], "success")
        self.assertEqual(len(summary["output_files"]), 1)

    def test_failed_export_blocks_multiwfn(self) -> None:
        marker = self.root / "multiwfn.started"
        program = self._program(f"touch {marker}")
        request = MultiwfnAnalysisRequest(
            export_result=self._export(successful=False),
            executable=program,
            command_provider=UserCommandProvider(("q",)),
            work_directory=self.root / "analysis",
            log_file=Path("multiwfn.log"),
        )

        result = MultiwfnAnalyzer().analyze(request)

        self.assertEqual(result.status, MultiwfnAnalysisStatus.EXPORT_REJECTED)
        self.assertFalse(marker.exists())
        self.assertTrue(result.summary_file.is_file())

    def test_missing_expected_file_fails_validation(self) -> None:
        program = self._program("cat > /dev/null\necho done")
        request = MultiwfnAnalysisRequest(
            export_result=self._export(),
            executable=program,
            command_provider=UserCommandProvider(("q",)),
            work_directory=self.root / "analysis",
            log_file=Path("multiwfn.log"),
            expected_output_files=(Path("required.txt"),),
        )

        result = MultiwfnAnalyzer().analyze(request)

        self.assertEqual(result.status, MultiwfnAnalysisStatus.VALIDATION_FAILED)

    def test_custom_provider_is_extension_point_for_future_llm(self) -> None:
        class GeneratedCommandProvider:
            def provide(
                self, context: MultiwfnCommandContext
            ) -> MultiwfnCommands:
                self.context = context
                return MultiwfnCommands(("100", "q"))

        provider = GeneratedCommandProvider()
        program = self._program("cat > received.in")
        request = MultiwfnAnalysisRequest(
            export_result=self._export(),
            executable=program,
            command_provider=provider,
            work_directory=self.root / "analysis",
            log_file=Path("multiwfn.log"),
        )

        result = MultiwfnAnalyzer().analyze(request)

        self.assertTrue(result.successful)
        self.assertEqual(provider.context.wavefunction_format, "wfx")
        self.assertEqual(
            (request.work_directory / "received.in").read_text(encoding="utf-8"),
            "100\nq\n",
        )

    def test_overwrite_removes_stale_expected_output(self) -> None:
        analysis_dir = self.root / "analysis"
        analysis_dir.mkdir()
        stale = analysis_dir / "required.txt"
        stale.write_text("old result\n", encoding="utf-8")
        program = self._program("cat > /dev/null\necho done")
        request = MultiwfnAnalysisRequest(
            export_result=self._export(),
            executable=program,
            command_provider=UserCommandProvider(("q",)),
            work_directory=analysis_dir,
            log_file=Path("multiwfn.log"),
            expected_output_files=(Path("required.txt"),),
            overwrite_outputs=True,
        )

        result = MultiwfnAnalyzer().analyze(request)

        self.assertEqual(result.status, MultiwfnAnalysisStatus.VALIDATION_FAILED)
        self.assertFalse(stale.exists())

    def test_existing_log_is_preserved_when_overwrite_is_disabled(self) -> None:
        analysis_dir = self.root / "analysis"
        analysis_dir.mkdir()
        log = analysis_dir / "multiwfn.log"
        log.write_text("历史日志", encoding="utf-8")
        program = self._program("echo should-not-run")
        request = MultiwfnAnalysisRequest(
            export_result=self._export(),
            executable=program,
            command_provider=UserCommandProvider(("q",)),
            work_directory=analysis_dir,
            log_file=Path("multiwfn.log"),
        )

        result = MultiwfnAnalyzer().analyze(request)

        self.assertEqual(result.status, MultiwfnAnalysisStatus.INVALID_REQUEST)
        self.assertEqual(log.read_text(encoding="utf-8"), "历史日志")

    def test_outputs_must_be_distinct(self) -> None:
        with self.assertRaisesRegex(ValueError, "路径必须互不相同"):
            MultiwfnAnalysisRequest(
                export_result=self._export(),
                executable=self.root / "Multiwfn",
                command_provider=UserCommandProvider(("q",)),
                work_directory=self.root / "analysis",
                log_file=Path("same.out"),
                summary_file=Path("same.out"),
            )


if __name__ == "__main__":
    unittest.main()
