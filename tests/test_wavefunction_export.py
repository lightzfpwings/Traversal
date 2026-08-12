from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chem_traversal.modules import (
    ExecutionResult,
    ExecutionStatus,
    WavefunctionExporter,
    WavefunctionExportRequest,
    WavefunctionExportStatus,
    WavefunctionFormat,
)


class WavefunctionExporterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.source = self.root / "water.gbw"
        self.source.write_text("mock gbw", encoding="utf-8")
        self.output = self.root / "water.wfx"
        self.log = self.root / "water.wfx.export.log"

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def _calculation(self, successful: bool = True) -> ExecutionResult:
        return ExecutionResult(
            software="orca",
            status=(
                ExecutionStatus.SUCCESS
                if successful
                else ExecutionStatus.PROCESS_FAILED
            ),
            command=("orca", "water.inp"),
            return_code=0 if successful else 1,
            message="模拟计算",
            output_file=self.root / "water.out",
            log_file=self.root / "water.execution.log",
            duration_seconds=1.0,
        )

    def _program(self, body: str) -> Path:
        program = self.root / "mock_converter"
        program.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        program.chmod(0o755)
        return program

    def test_exports_and_validates_wfx_after_successful_calculation(self) -> None:
        program = self._program(
            "printf '<Number of Nuclei>\\n1\\n' > water.generated.wfx\n"
            "echo converted"
        )
        request = WavefunctionExportRequest(
            calculation_result=self._calculation(),
            source_file=self.source,
            output_file=self.output,
            wavefunction_format=WavefunctionFormat.WFX,
            executable=program,
            arguments=("water",),
            generated_file=self.root / "water.generated.wfx",
            log_file=self.log,
        )

        result = WavefunctionExporter().export(request)

        self.assertTrue(result.successful)
        self.assertTrue(self.output.is_file())
        self.assertFalse((self.root / "water.generated.wfx").exists())
        self.assertIn("converted", self.log.read_text(encoding="utf-8"))

    def test_failed_calculation_blocks_converter(self) -> None:
        marker = self.root / "converter.started"
        program = self._program(f"touch {marker}")
        request = WavefunctionExportRequest(
            calculation_result=self._calculation(successful=False),
            source_file=self.source,
            output_file=self.output,
            wavefunction_format=WavefunctionFormat.WFX,
            executable=program,
            arguments=(),
            log_file=self.log,
        )

        result = WavefunctionExporter().export(request)

        self.assertEqual(
            result.status, WavefunctionExportStatus.CALCULATION_REJECTED
        )
        self.assertFalse(marker.exists())
        self.assertTrue(self.log.is_file())

    def test_invalid_generated_content_is_rejected(self) -> None:
        program = self._program("echo not-a-wavefunction > water.wfx")
        request = WavefunctionExportRequest(
            calculation_result=self._calculation(),
            source_file=self.source,
            output_file=self.output,
            wavefunction_format=WavefunctionFormat.WFX,
            executable=program,
            arguments=(),
            log_file=self.log,
        )

        result = WavefunctionExporter().export(request)

        self.assertEqual(result.status, WavefunctionExportStatus.VALIDATION_FAILED)

    def test_overwrite_removes_stale_output_before_validation(self) -> None:
        self.output.write_text("<Number of Nuclei>\n1\n", encoding="utf-8")
        program = self._program("echo converter-did-not-create-output")
        request = WavefunctionExportRequest(
            calculation_result=self._calculation(),
            source_file=self.source,
            output_file=self.output,
            wavefunction_format=WavefunctionFormat.WFX,
            executable=program,
            arguments=(),
            log_file=self.log,
            overwrite_output=True,
        )

        result = WavefunctionExporter().export(request)

        self.assertEqual(result.status, WavefunctionExportStatus.OUTPUT_MISSING)
        self.assertFalse(self.output.exists())

    def test_existing_log_is_preserved_on_rejected_export(self) -> None:
        self.log.write_text("历史日志", encoding="utf-8")
        request = WavefunctionExportRequest(
            calculation_result=self._calculation(successful=False),
            source_file=self.source,
            output_file=self.output,
            wavefunction_format=WavefunctionFormat.WFX,
            executable=self.root / "missing",
            arguments=(),
            log_file=self.log,
        )

        result = WavefunctionExporter().export(request)

        self.assertEqual(result.status, WavefunctionExportStatus.CALCULATION_REJECTED)
        self.assertEqual(self.log.read_text(encoding="utf-8"), "历史日志")

    def test_log_cannot_alias_output(self) -> None:
        with self.assertRaisesRegex(ValueError, "日志不能与输出"):
            WavefunctionExportRequest(
                calculation_result=self._calculation(),
                source_file=self.source,
                output_file=self.output,
                wavefunction_format=WavefunctionFormat.WFX,
                executable=self.root / "converter",
                arguments=(),
                log_file=self.output,
            )


if __name__ == "__main__":
    unittest.main()
