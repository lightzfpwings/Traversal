import os
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chem_traversal.modules import (
    LocalEnvironmentPreflight,
    PreflightConfig,
    PreflightFailedError,
    PreflightGate,
    PreflightResult,
    PreflightStatus,
)


class LocalEnvironmentPreflightTest(unittest.TestCase):
    """使用模拟程序测试预检逻辑，不要求本机安装任何计算软件。"""

    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.preflight = LocalEnvironmentPreflight()

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def _make_executable(self, body: str, executable: bool = True) -> Path:
        """创建一个模拟 Linux 软件命令。"""

        path = self.root / "mock_orca"
        path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        if executable:
            path.chmod(0o755)
        return path

    def test_explicit_executable_is_ready(self) -> None:
        executable = self._make_executable('echo "ORCA mock"')

        result = self.preflight.check(
            PreflightConfig(software="orca", executable=executable)
        )

        self.assertTrue(result.ready)
        self.assertEqual(result.executable, executable.resolve())

    def test_missing_executable_is_reported(self) -> None:
        result = self.preflight.check(
            PreflightConfig(software="orca", executable=self.root / "missing")
        )

        self.assertEqual(result.status, PreflightStatus.NOT_FOUND)

    def test_non_executable_file_is_reported(self) -> None:
        executable = self._make_executable("exit 0", executable=False)
        # 临时文件权限可能受 umask 影响，明确移除所有执行位。
        executable.chmod(os.stat(executable).st_mode & ~0o111)

        result = self.preflight.check(
            PreflightConfig(software="orca", executable=executable)
        )

        self.assertEqual(result.status, PreflightStatus.NOT_EXECUTABLE)

    def test_version_probe_collects_output(self) -> None:
        executable = self._make_executable('echo "Program Version 6.1.1 - RELEASE"')

        result = self.preflight.check(
            PreflightConfig(
                software="orca",
                executable=executable,
                check_version=True,
            )
        )

        self.assertEqual(result.status, PreflightStatus.READY)
        self.assertEqual(result.version_output, "Program Version 6.1.1 - RELEASE")

    def test_orca_611_banner_accepts_known_probe_exit_code_two(self) -> None:
        executable = self._make_executable(
            'echo "     Program Version 6.1.1 - RELEASE   -"; '
            'echo "Cannot open input file: --version"; exit 2'
        )

        result = self.preflight.check(
            PreflightConfig(
                software="orca",
                executable=executable,
                check_version=True,
            )
        )

        self.assertEqual(result.status, PreflightStatus.READY)
        self.assertEqual(result.version_output, "Program Version 6.1.1 - RELEASE")
        self.assertIn("可接受", result.message)

    def test_orca_exit_two_with_a_different_error_is_rejected(self) -> None:
        executable = self._make_executable(
            'echo "Program Version 6.1.1 - RELEASE"; '
            'echo "could not load a calculation module"; exit 2'
        )

        result = self.preflight.check(PreflightConfig("orca", executable, check_version=True))

        self.assertEqual(result.status, PreflightStatus.VERSION_CHECK_FAILED)
        self.assertIn("could not load", result.version_output)

    def test_orca_default_probe_ignores_a_caller_file_named_version(self) -> None:
        executable = self._make_executable(
            'test ! -f "$1" || exit 7; '
            'echo "Program Version 6.1.1 - RELEASE"; '
            'echo "Cannot open input file: --version"; exit 2'
        )
        example = self.root / "--version"
        example.touch()
        original_directory = Path.cwd()
        try:
            os.chdir(self.root)
            result = self.preflight.check(PreflightConfig("orca", executable, check_version=True))
        finally:
            os.chdir(original_directory)

        self.assertTrue(result.ready)
        self.assertTrue(example.is_file())

    def test_orca_nonzero_probe_without_version_banner_fails(self) -> None:
        executable = self._make_executable(
            'echo "Cannot open input file: --version"; exit 2'
        )

        result = self.preflight.check(
            PreflightConfig(
                software="orca",
                executable=executable,
                check_version=True,
            )
        )

        self.assertEqual(result.status, PreflightStatus.VERSION_CHECK_FAILED)

    def test_unsafe_default_version_probe_is_not_guessed(self) -> None:
        executable = self._make_executable("exit 0")

        result = self.preflight.check(
            PreflightConfig(
                software="vasp",
                executable=executable,
                check_version=True,
            )
        )

        self.assertEqual(result.status, PreflightStatus.VERSION_CHECK_FAILED)

    def test_multiwfn_can_use_explicit_executable(self) -> None:
        executable = self._make_executable("exit 0")

        result = self.preflight.check(
            PreflightConfig(software="multiwfn", executable=executable)
        )

        self.assertEqual(result.status, PreflightStatus.READY)


class PreflightGateTest(unittest.TestCase):
    """验证失败终止、错误展示、日志写入和旧日志归档。"""

    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.log_path = self.root / "logs" / "preflight.log"
        self.gate = PreflightGate()

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    @staticmethod
    def _result(status: PreflightStatus) -> PreflightResult:
        return PreflightResult(
            software="orca",
            status=status,
            executable=None,
            message="模拟预检结果",
        )

    def test_failure_is_displayed_logged_and_raises(self) -> None:
        """失败时同时展示报告、创建日志并阻止后续流程。"""

        output = io.StringIO()
        with self.assertRaises(PreflightFailedError):
            self.gate.require_ready(
                [self._result(PreflightStatus.NOT_FOUND)],
                self.log_path,
                output=output,
            )

        report = self.log_path.read_text(encoding="utf-8")
        self.assertIn("环境预检失败", report)
        self.assertIn("状态：not_found", report)
        self.assertEqual(output.getvalue(), report)

    def test_success_archives_previous_error_log(self) -> None:
        """下次通过时把旧的 .log 改名为 .log.back。"""

        self.log_path.parent.mkdir(parents=True)
        self.log_path.write_text("上一次错误", encoding="utf-8")

        self.gate.require_ready(
            [self._result(PreflightStatus.READY)], self.log_path
        )

        backup_path = self.log_path.with_name("preflight.log.back")
        self.assertFalse(self.log_path.exists())
        self.assertEqual(backup_path.read_text(encoding="utf-8"), "上一次错误")

    def test_repeated_success_does_not_create_empty_log(self) -> None:
        """没有历史错误时，通过预检不会产生含义不明的空日志。"""

        self.gate.require_ready(
            [self._result(PreflightStatus.READY)], self.log_path
        )

        self.assertFalse(self.log_path.exists())
        self.assertFalse(self.log_path.with_name("preflight.log.back").exists())


if __name__ == "__main__":
    unittest.main()
