"""将外部提供的命令序列可靠地传递给 Multiwfn。"""

from __future__ import annotations

import json
import os
import shlex
import signal
import subprocess
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from time import monotonic
from typing import Optional, Protocol

from .step04_wavefunction_export import (
    WavefunctionExportResult,
    WavefunctionFileValidator,
)


class MultiwfnAnalysisStatus(str, Enum):
    """Multiwfn 分析的标准状态。"""

    SUCCESS = "success"
    EXPORT_REJECTED = "export_rejected"
    INVALID_REQUEST = "invalid_request"
    TOOL_NOT_FOUND = "tool_not_found"
    START_FAILED = "start_failed"
    TIMEOUT = "timeout"
    PROCESS_FAILED = "process_failed"
    VALIDATION_FAILED = "validation_failed"


@dataclass(frozen=True)
class MultiwfnCommandContext:
    """命令提供器可用于生成命令的最小上下文。

    未来的 LLM 命令提供器可以读取这里的信息和自己的用户需求，但执行模块
    不关心命令如何产生。
    """

    wavefunction_file: Path
    wavefunction_format: str


@dataclass(frozen=True)
class MultiwfnCommands:
    """已经生成、可以直接发送给 Multiwfn 的命令序列。"""

    commands: tuple[str, ...]

    def __post_init__(self) -> None:
        if any("\x00" in command for command in self.commands):
            raise ValueError("Multiwfn 命令不能包含空字符")

    @property
    def input_text(self) -> str:
        return "\n".join(self.commands) + "\n"


class MultiwfnCommandProvider(Protocol):
    """Multiwfn 命令来源接口。

    当前可以使用 `UserCommandProvider`。后续接入 LLM 时，只需新增实现该接口
    的提供器，将自然语言需求转换成 `MultiwfnCommands`。
    """

    def provide(self, context: MultiwfnCommandContext) -> MultiwfnCommands:
        """根据上下文返回最终命令，不负责执行 Multiwfn。"""


@dataclass(frozen=True)
class UserCommandProvider:
    """原样返回用户指定的 Multiwfn 命令。"""

    commands: tuple[str, ...]

    def provide(self, context: MultiwfnCommandContext) -> MultiwfnCommands:
        del context
        return MultiwfnCommands(self.commands)


@dataclass(frozen=True)
class MultiwfnAnalysisRequest:
    """一次 Multiwfn 命令执行请求。"""

    export_result: WavefunctionExportResult
    executable: Path
    command_provider: MultiwfnCommandProvider
    work_directory: Path
    log_file: Path
    command_file: Optional[Path] = None
    summary_file: Optional[Path] = None
    expected_output_files: tuple[Path, ...] = ()
    success_markers: tuple[str, ...] = ()
    failure_markers: tuple[str, ...] = ()
    timeout_seconds: Optional[float] = 300.0
    overwrite_outputs: bool = False

    def __post_init__(self) -> None:
        work_directory = Path(self.work_directory).expanduser().resolve(strict=False)

        def resolve_from_workdir(path: Path) -> Path:
            candidate = Path(path).expanduser()
            if not candidate.is_absolute():
                candidate = work_directory / candidate
            return candidate.resolve(strict=False)

        log_file = resolve_from_workdir(self.log_file)
        command_file = resolve_from_workdir(
            self.command_file or "multiwfn.commands.in"
        )
        summary_file = resolve_from_workdir(
            self.summary_file or "multiwfn.summary.json"
        )
        expected = tuple(
            resolve_from_workdir(path) for path in self.expected_output_files
        )

        object.__setattr__(self, "work_directory", work_directory)
        object.__setattr__(self, "log_file", log_file)
        object.__setattr__(self, "command_file", command_file)
        object.__setattr__(self, "summary_file", summary_file)
        object.__setattr__(self, "expected_output_files", expected)
        object.__setattr__(
            self, "executable", Path(self.executable).expanduser().resolve(strict=False)
        )
        protected_outputs = (log_file, command_file, summary_file, *expected)
        if len(set(protected_outputs)) != len(protected_outputs):
            raise ValueError("Multiwfn 日志、命令、摘要和预期输出路径必须互不相同")
        wavefunction_file = self.export_result.output_file.resolve(strict=False)
        for path in protected_outputs:
            try:
                path.relative_to(work_directory)
            except ValueError as error:
                raise ValueError(f"Multiwfn 产物必须位于工作目录内：{path}") from error
            if path == wavefunction_file:
                raise ValueError("Multiwfn 产物不能覆盖输入波函数文件")
        if self.timeout_seconds is not None and self.timeout_seconds <= 0:
            raise ValueError("Multiwfn 分析超时时间必须大于 0")


@dataclass(frozen=True)
class MultiwfnAnalysisResult:
    """Multiwfn 分析结果及可供批量汇总的文件路径。"""

    status: MultiwfnAnalysisStatus
    wavefunction_file: Path
    log_file: Path
    command_file: Path
    summary_file: Path
    command: tuple[str, ...]
    return_code: Optional[int]
    message: str
    duration_seconds: float
    output_files: tuple[Path, ...] = ()

    @property
    def successful(self) -> bool:
        return self.status is MultiwfnAnalysisStatus.SUCCESS


class MultiwfnAnalyzer:
    """执行已经生成的命令，保留命令、原始输出和 JSON 摘要。"""

    def analyze(self, request: MultiwfnAnalysisRequest) -> MultiwfnAnalysisResult:
        started_at = datetime.now().astimezone()
        start_clock = monotonic()
        wavefunction_file = request.export_result.output_file
        command = (str(request.executable), str(wavefunction_file))

        if not request.export_result.successful:
            return self._finish(
                request,
                MultiwfnAnalysisStatus.EXPORT_REJECTED,
                command,
                None,
                "文本波函数导出未成功，拒绝启动 Multiwfn",
                started_at,
                start_clock,
            )

        validation = WavefunctionFileValidator().validate(
            wavefunction_file, request.export_result.wavefunction_format
        )
        if not validation.valid:
            return self._finish(
                request,
                MultiwfnAnalysisStatus.VALIDATION_FAILED,
                command,
                None,
                validation.message,
                started_at,
                start_clock,
            )

        invalid_reason = self._validate_request(request)
        if invalid_reason is not None:
            return self._finish(
                request,
                MultiwfnAnalysisStatus.INVALID_REQUEST,
                command,
                None,
                invalid_reason,
                started_at,
                start_clock,
            )

        if not request.executable.is_file() or not os.access(request.executable, os.X_OK):
            return self._finish(
                request,
                MultiwfnAnalysisStatus.TOOL_NOT_FOUND,
                command,
                None,
                f"Multiwfn 不存在或不可执行：{request.executable}",
                started_at,
                start_clock,
            )

        context = MultiwfnCommandContext(
            wavefunction_file=wavefunction_file,
            wavefunction_format=request.export_result.wavefunction_format.value,
        )
        try:
            commands = request.command_provider.provide(context)
        except Exception as error:
            return self._finish(
                request,
                MultiwfnAnalysisStatus.INVALID_REQUEST,
                command,
                None,
                f"无法获得 Multiwfn 命令：{error}",
                started_at,
                start_clock,
            )

        request.work_directory.mkdir(parents=True, exist_ok=True)
        self._prepare_expected_outputs(request)
        request.command_file.write_text(commands.input_text, encoding="utf-8")

        return_code: Optional[int] = None
        output = ""
        status = MultiwfnAnalysisStatus.SUCCESS
        message = "Multiwfn 分析完成"
        try:
            process = subprocess.Popen(
                list(command),
                cwd=request.work_directory,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
            )
            try:
                output, _ = process.communicate(
                    input=commands.input_text,
                    timeout=request.timeout_seconds,
                )
                return_code = process.returncode
            except subprocess.TimeoutExpired:
                self._terminate_process_group(process)
                output, _ = process.communicate()
                return_code = process.returncode
                status = MultiwfnAnalysisStatus.TIMEOUT
                message = f"Multiwfn 分析超过超时限制：{request.timeout_seconds} 秒"
        except OSError as error:
            status = MultiwfnAnalysisStatus.START_FAILED
            message = f"无法启动 Multiwfn：{error}"

        if status is MultiwfnAnalysisStatus.SUCCESS and return_code != 0:
            status = MultiwfnAnalysisStatus.PROCESS_FAILED
            message = f"Multiwfn 退出码为 {return_code}"

        if status is MultiwfnAnalysisStatus.SUCCESS:
            found_failures = [
                marker
                for marker in request.failure_markers
                if marker in output
            ]
            missing_success = [
                marker
                for marker in request.success_markers
                if marker not in output
            ]
            missing_files = [
                path
                for path in request.expected_output_files
                if not path.is_file()
            ]
            if found_failures:
                status = MultiwfnAnalysisStatus.VALIDATION_FAILED
                message = f"Multiwfn 输出中发现失败标志：{', '.join(found_failures)}"
            elif missing_success:
                status = MultiwfnAnalysisStatus.VALIDATION_FAILED
                message = f"Multiwfn 输出中缺少成功标志：{', '.join(missing_success)}"
            elif missing_files:
                status = MultiwfnAnalysisStatus.VALIDATION_FAILED
                message = "Multiwfn 未生成预期文件：" + ", ".join(
                    str(path) for path in missing_files
                )

        return self._finish(
            request,
            status,
            command,
            return_code,
            message,
            started_at,
            start_clock,
            output,
        )

    @staticmethod
    def _validate_request(request: MultiwfnAnalysisRequest) -> Optional[str]:
        if request.work_directory.exists() and not request.work_directory.is_dir():
            return f"Multiwfn 工作路径不是目录：{request.work_directory}"
        protected_outputs = (
            request.log_file,
            request.command_file,
            request.summary_file,
            *request.expected_output_files,
        )
        directories = [
            path for path in protected_outputs if path.exists() and path.is_dir()
        ]
        if directories:
            return "Multiwfn 产物路径不能是目录：" + ", ".join(
                str(path) for path in directories
            )
        if not request.overwrite_outputs:
            existing = [path for path in protected_outputs if path.exists()]
            if existing:
                return "分析输出已经存在，且未允许覆盖：" + ", ".join(
                    str(path) for path in existing
                )
        return None

    @staticmethod
    def _prepare_expected_outputs(request: MultiwfnAnalysisRequest) -> None:
        """覆盖模式先清除旧的预期产物，避免把残留文件误判为本次结果。"""

        if not request.overwrite_outputs:
            return
        for path in request.expected_output_files:
            if path.exists() or path.is_symlink():
                path.unlink()

    @staticmethod
    def _terminate_process_group(process: subprocess.Popen) -> None:
        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        except ProcessLookupError:
            process.wait()

    def _finish(
        self,
        request: MultiwfnAnalysisRequest,
        status: MultiwfnAnalysisStatus,
        command: tuple[str, ...],
        return_code: Optional[int],
        message: str,
        started_at: datetime,
        start_clock: float,
        output: str = "",
    ) -> MultiwfnAnalysisResult:
        duration = monotonic() - start_clock
        output_files = tuple(
            path
            for path in request.expected_output_files
            if path.is_file()
        )
        result = MultiwfnAnalysisResult(
            status=status,
            wavefunction_file=request.export_result.output_file,
            log_file=request.log_file,
            command_file=request.command_file,
            summary_file=request.summary_file,
            command=command,
            return_code=return_code,
            message=message,
            duration_seconds=duration,
            output_files=output_files,
        )
        self._write_log(result, request, started_at, output)
        self._write_summary(result, request)
        return result

    @staticmethod
    def _write_log(
        result: MultiwfnAnalysisResult,
        request: MultiwfnAnalysisRequest,
        started_at: datetime,
        output: str,
    ) -> None:
        if result.log_file.exists() and not request.overwrite_outputs:
            return
        result.log_file.parent.mkdir(parents=True, exist_ok=True)
        report = "\n".join(
            (
                "Multiwfn 波函数分析报告",
                f"状态：{result.status.value}",
                f"开始时间：{started_at.isoformat(timespec='seconds')}",
                f"耗时（秒）：{result.duration_seconds:.3f}",
                f"波函数文件：{result.wavefunction_file}",
                f"命令：{shlex.join(result.command)}",
                f"退出码：{result.return_code if result.return_code is not None else '无'}",
                f"说明：{result.message}",
                "",
                "Multiwfn 原始输出：",
                output.rstrip() or "无",
                "",
            )
        )
        result.log_file.write_text(report, encoding="utf-8")

    @staticmethod
    def _write_summary(
        result: MultiwfnAnalysisResult, request: MultiwfnAnalysisRequest
    ) -> None:
        if result.summary_file.exists() and not request.overwrite_outputs:
            return
        result.summary_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "status": result.status.value,
            "wavefunction_file": str(result.wavefunction_file),
            "log_file": str(result.log_file),
            "command_file": str(result.command_file),
            "return_code": result.return_code,
            "message": result.message,
            "duration_seconds": round(result.duration_seconds, 6),
            "output_files": [str(path) for path in result.output_files],
        }
        result.summary_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
