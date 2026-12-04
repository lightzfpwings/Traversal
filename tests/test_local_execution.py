import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from chem_traversal.modules import (
    CleanupPolicy,
    ExecutionRequest,
    ExecutionStatus,
    LocalCalculationRunner,
    OutputMarkerValidator,
    PreflightResult,
    PreflightStatus,
    ValidationContext,
)


class LocalCalculationRunnerTest(unittest.TestCase):
    """使用模拟专业软件覆盖本地执行器的主要分支。"""

    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.input_file = self.root / "water.inp"
        self.input_file.write_text("模拟输入", encoding="utf-8")
        self.output_file = self.root / "water.out"
        self.log_file = self.root / "water.execution.log"
        self.runner = LocalCalculationRunner()

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def _make_program(self, body: str) -> Path:
        """创建可以代替 ORCA/CP2K 等软件的 Linux Shell 测试程序。"""

        executable = self.root / "mock_program"
        executable.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        executable.chmod(0o755)
        return executable

    @staticmethod
    def _preflight(executable: Path, ready: bool = True) -> PreflightResult:
        return PreflightResult(
            software="orca",
            status=PreflightStatus.READY if ready else PreflightStatus.NOT_FOUND,
            executable=executable if ready else None,
            message="模拟预检结果",
        )

    def _request(self, **overrides) -> ExecutionRequest:
        values = {
            "arguments": (self.input_file.name,),
            "work_directory": self.root,
            "input_file": self.input_file,
            "output_file": self.output_file,
            "log_file": self.log_file,
        }
        values.update(overrides)
        return ExecutionRequest(**values)

    def test_success_can_continue_to_postprocessing(self) -> None:
        """进程和输出验证均通过时，返回可进入后处理的成功状态。"""

        executable = self._make_program('echo "NORMAL TERMINATION"')
        result = self.runner.run(
            self._preflight(executable),
            self._request(),
            OutputMarkerValidator(required_markers=("NORMAL TERMINATION",)),
        )

        self.assertTrue(result.successful)
        self.assertEqual(result.status, ExecutionStatus.SUCCESS)
        self.assertIn("状态：success", self.log_file.read_text(encoding="utf-8"))

    def test_failed_process_quarantines_only_new_garbage(self) -> None:
        """失败时保留输入、输出和旧文件，只隔离本次新生成的垃圾文件。"""

        old_file = self.root / "existing.data"
        old_file.write_text("运行前已有", encoding="utf-8")
        executable = self._make_program('touch scratch.tmp\necho "FAILED"\nexit 2')

        result = self.runner.run(self._preflight(executable), self._request())

        self.assertEqual(result.status, ExecutionStatus.PROCESS_FAILED)
        self.assertTrue(self.input_file.exists())
        self.assertTrue(self.output_file.exists())
        self.assertTrue(self.log_file.exists())
        self.assertTrue(old_file.exists())
        self.assertFalse((self.root / "scratch.tmp").exists())
        self.assertTrue((self.root / ".failed_artifacts" / "scratch.tmp").exists())
        self.assertIn("scratch.tmp", self.log_file.read_text(encoding="utf-8"))

    def test_delete_policy_removes_only_new_garbage(self) -> None:
        """用户明确选择 delete 时，永久删除本次新增且未受保护的文件。"""

        executable = self._make_program("touch delete.me\nexit 3")
        result = self.runner.run(
            self._preflight(executable),
            self._request(cleanup_policy=CleanupPolicy.DELETE),
        )

        self.assertEqual(result.status, ExecutionStatus.PROCESS_FAILED)
        self.assertFalse((self.root / "delete.me").exists())
        self.assertTrue(self.input_file.exists())
        self.assertTrue(self.output_file.exists())

    def test_missing_success_marker_uses_validation_failed_branch(self) -> None:
        """退出码为零但缺少正常结束标志时，不能误判为计算成功。"""

        executable = self._make_program('echo "calculation stopped"')
        result = self.runner.run(
            self._preflight(executable),
            self._request(),
            OutputMarkerValidator(required_markers=("NORMAL TERMINATION",)),
        )

        self.assertEqual(result.status, ExecutionStatus.VALIDATION_FAILED)
        self.assertFalse(result.successful)

    def test_rejected_preflight_never_starts_command(self) -> None:
        """未通过预检时直接记录并返回，不创建计算进程。"""

        result = self.runner.run(
            self._preflight(self.root / "missing", ready=False), self._request()
        )

        self.assertEqual(result.status, ExecutionStatus.PREFLIGHT_REJECTED)
        self.assertFalse(self.output_file.exists())
        self.assertTrue(self.log_file.exists())

    def test_existing_output_requires_explicit_overwrite(self) -> None:
        """默认不覆盖历史输出，避免重跑时破坏已有计算结果。"""

        self.output_file.write_text("历史输出", encoding="utf-8")
        executable = self._make_program('echo "new output"')
        result = self.runner.run(self._preflight(executable), self._request())

        self.assertEqual(result.status, ExecutionStatus.INVALID_REQUEST)
        self.assertEqual(self.output_file.read_text(encoding="utf-8"), "历史输出")

    def test_execution_log_cannot_overwrite_input_or_output(self) -> None:
        original_input = self.input_file.read_text(encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "输入文件和执行日志"):
            self._request(log_file=self.input_file)
        self.assertEqual(self.input_file.read_text(encoding="utf-8"), original_input)

        with self.assertRaisesRegex(ValueError, "输出文件和执行日志"):
            self._request(log_file=self.output_file)
        self.assertFalse(self.output_file.exists())

    def test_log_cannot_alias_input_via_hard_link(self) -> None:
        os.link(self.input_file, self.log_file)

        with self.assertRaisesRegex(ValueError, "输入文件和执行日志"):
            self._request()

        self.assertEqual(self.input_file.read_text(encoding="utf-8"), "模拟输入")

    def test_marker_search_preserves_matches_at_chunk_boundaries(self) -> None:
        validator = OutputMarkerValidator(
            required_markers=("NORMAL\nTERMINATION",), failure_markers=("STOPPED",)
        )
        context = ValidationContext("orca", self.root, self.input_file, self.output_file, 0)
        prefix = " " * (64 * 1024 - 3)
        self.output_file.write_text(prefix + "NORMAL\nTERMINATION", encoding="utf-8")

        self.assertTrue(validator.validate(context).success)

        self.output_file.write_text(prefix + "NORMAL\nTERMINATION\nSTOPPED", encoding="utf-8")
        validation = validator.validate(context)
        self.assertFalse(validation.success)
        self.assertIn("STOPPED", validation.message)

    def test_user_interrupt_terminates_the_started_process_group(self) -> None:
        executable = self._make_program("exit 0")
        with patch("chem_traversal.modules.step03_local_execution.subprocess.Popen") as popen:
            process = popen.return_value
            process.wait.side_effect = KeyboardInterrupt
            with patch.object(self.runner, "_terminate_process_group") as terminate:
                with self.assertRaises(KeyboardInterrupt):
                    self.runner.run(self._preflight(executable), self._request())
                terminate.assert_called_once_with(process)


if __name__ == "__main__":
    unittest.main()
