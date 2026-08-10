import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chem_traversal.modules import (
    MultiwfnAnalysisResult,
    MultiwfnAnalysisStatus,
    ParsedResult,
    ResultParseContext,
    ResultParseRequest,
    ResultParseStatus,
    ResultParserRunner,
)


class ChargeCsvParser:
    def parse(self, context: ResultParseContext) -> ParsedResult:
        source = context.output_files[0]
        rows = source.read_text(encoding="utf-8").splitlines()[1:]
        charges = []
        for row in rows:
            atom, charge = row.split(",")
            charges.append({"atom": int(atom), "charge": float(charge)})
        return ParsedResult(
            data={
                "kind": context.task_name,
                "charges": charges,
                "total_charge": round(sum(item["charge"] for item in charges), 6),
            },
            warnings=("测试解析器仅用于 CSV 示例",),
        )


class FailingParser:
    def parse(self, context: ResultParseContext) -> ParsedResult:
        del context
        raise RuntimeError("无法识别输出格式")


class NonJsonParser:
    def parse(self, context: ResultParseContext) -> ParsedResult:
        del context
        return ParsedResult(data={"bad": object()})


class ResultParserRunnerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.charges = self.root / "charges.csv"
        self.charges.write_text("atom,charge\n1,-0.5\n2,0.25\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def _analysis(self, successful: bool = True) -> MultiwfnAnalysisResult:
        return MultiwfnAnalysisResult(
            status=(
                MultiwfnAnalysisStatus.SUCCESS
                if successful
                else MultiwfnAnalysisStatus.PROCESS_FAILED
            ),
            wavefunction_file=self.root / "water.wfx",
            log_file=self.root / "multiwfn.log",
            command_file=self.root / "multiwfn.commands.in",
            summary_file=self.root / "multiwfn.summary.json",
            command=("Multiwfn", "water.wfx"),
            return_code=0 if successful else 1,
            message="模拟分析",
            duration_seconds=1.0,
            output_files=(self.charges,),
        )

    def test_custom_parser_writes_standard_json_result(self) -> None:
        request = ResultParseRequest(
            analysis_result=self._analysis(),
            parser=ChargeCsvParser(),
            output_file=self.root / "parsed" / "charges.json",
            task_name="hirshfeld_charge",
            metadata={"basis": "def2-SVP"},
        )

        result = ResultParserRunner().parse(request)

        self.assertTrue(result.successful)
        self.assertEqual(result.data["total_charge"], -0.25)
        payload = json.loads(request.output_file.read_text(encoding="utf-8"))
        self.assertEqual(payload["status"], "success")
        self.assertEqual(payload["task_name"], "hirshfeld_charge")
        self.assertEqual(payload["metadata"]["basis"], "def2-SVP")
        self.assertEqual(len(payload["data"]["charges"]), 2)

    def test_failed_analysis_blocks_parser(self) -> None:
        request = ResultParseRequest(
            analysis_result=self._analysis(successful=False),
            parser=ChargeCsvParser(),
            output_file=self.root / "charges.json",
        )

        result = ResultParserRunner().parse(request)

        self.assertEqual(result.status, ResultParseStatus.ANALYSIS_REJECTED)
        self.assertFalse(request.output_file.exists())

    def test_existing_output_requires_overwrite_flag(self) -> None:
        output = self.root / "charges.json"
        output.write_text("old\n", encoding="utf-8")
        request = ResultParseRequest(
            analysis_result=self._analysis(),
            parser=ChargeCsvParser(),
            output_file=output,
        )

        result = ResultParserRunner().parse(request)

        self.assertEqual(result.status, ResultParseStatus.INVALID_REQUEST)
        self.assertEqual(output.read_text(encoding="utf-8"), "old\n")

    def test_parser_exception_is_reported_without_writing_output(self) -> None:
        request = ResultParseRequest(
            analysis_result=self._analysis(),
            parser=FailingParser(),
            output_file=self.root / "charges.json",
        )

        result = ResultParserRunner().parse(request)

        self.assertEqual(result.status, ResultParseStatus.PARSER_FAILED)
        self.assertIn("无法识别输出格式", result.message)
        self.assertFalse(request.output_file.exists())

    def test_non_json_serializable_result_is_rejected(self) -> None:
        request = ResultParseRequest(
            analysis_result=self._analysis(),
            parser=NonJsonParser(),
            output_file=self.root / "charges.json",
        )

        result = ResultParserRunner().parse(request)

        self.assertEqual(result.status, ResultParseStatus.SERIALIZATION_FAILED)
        self.assertFalse(request.output_file.exists())

    def test_output_cannot_overwrite_analysis_source(self) -> None:
        original = self.charges.read_text(encoding="utf-8")
        request = ResultParseRequest(
            analysis_result=self._analysis(),
            parser=ChargeCsvParser(),
            output_file=self.charges,
            overwrite_output=True,
        )

        result = ResultParserRunner().parse(request)

        self.assertEqual(result.status, ResultParseStatus.INVALID_REQUEST)
        self.assertEqual(self.charges.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()
