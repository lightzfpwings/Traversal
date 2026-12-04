"""通用本地计算执行模块：调用已通过预检的软件并处理执行分支。"""

from __future__ import annotations

import os
import shlex
import shutil
import signal
import subprocess
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from math import isfinite
from pathlib import Path
from time import monotonic
from typing import Optional, Protocol

from ._paths import same_file
from .step02_environment_preflight import PreflightResult


class ExecutionStatus(str, Enum):
    """本地计算执行的标准结果，链接模块只需要判断这些状态。"""

    SUCCESS = "success"
    PREFLIGHT_REJECTED = "preflight_rejected"
    INVALID_REQUEST = "invalid_request"
    START_FAILED = "start_failed"
    TIMEOUT = "timeout"
    PROCESS_FAILED = "process_failed"
    VALIDATION_FAILED = "validation_failed"


class CleanupPolicy(str, Enum):
    """计算失败后对本次新增文件采用的处理方式。"""

    KEEP = "keep"
    QUARANTINE = "quarantine"
    DELETE = "delete"


@dataclass(frozen=True)
class ValidationContext:
    """完成状态验证器可以读取的计算现场信息。"""

    software: str
    work_directory: Path
    input_file: Path
    output_file: Path
    return_code: int


@dataclass(frozen=True)
class ValidationResult:
    """专业软件输出文件的验证结果。"""

    success: bool
    message: str


class ResultValidator(Protocol):
    """所有软件结果验证器必须实现的接口。"""

    def validate(self, context: ValidationContext) -> ValidationResult:
        """判断进程结束后，专业软件是否在科学意义上正常完成。"""


class ExitCodeValidator:
    """只要求进程退出码为零，适合测试或尚未配置软件规则的阶段。"""

    def validate(self, context: ValidationContext) -> ValidationResult:
        if context.return_code == 0:
            return ValidationResult(True, "进程退出码为 0")
        return ValidationResult(False, f"进程退出码为 {context.return_code}")


@dataclass(frozen=True)
class OutputMarkerValidator:
    """通过输出文件中的成功与失败标志判断计算是否完成。

    `required_markers` 中的所有文本都必须出现；`failure_markers` 中任意文本
    出现都会判定为失败。后续可以针对 ORCA、Gaussian 等软件配置不同标志。
    """

    required_markers: tuple[str, ...] = ()
    failure_markers: tuple[str, ...] = ()

    def validate(self, context: ValidationContext) -> ValidationResult:
        if not context.output_file.is_file():
            return ValidationResult(False, f"输出文件不存在：{context.output_file}")

        remaining = set(self.required_markers + self.failure_markers)
        # 保留分块末尾，使跨越分块边界的标志也能匹配。
        overlap = max(map(len, remaining), default=1) - 1
        tail = ""
        try:
            with context.output_file.open(encoding="utf-8", errors="replace") as output:
                while remaining:
                    chunk = output.read(64 * 1024)
                    window = tail + chunk
                    remaining = {marker for marker in remaining if marker not in window}
                    if not chunk:
                        break
                    tail = window[-overlap:] if overlap > 0 else ""
        except OSError as error:
            return ValidationResult(False, f"无法读取输出文件：{error}")

        found_failures = [marker for marker in self.failure_markers if marker not in remaining]
        if found_failures:
            return ValidationResult(
                False, f"输出中发现失败标志：{', '.join(found_failures)}"
            )

        missing = [marker for marker in self.required_markers if marker in remaining]
        if missing:
            return ValidationResult(False, f"输出中缺少成功标志：{', '.join(missing)}")

        return ValidationResult(True, "输出文件标志检查通过")


@dataclass(frozen=True)
class ExecutionRequest:
    """用户提交给本地执行器的一次计算请求。

    `arguments` 只包含可执行程序后面的参数。真正的可执行程序路径取自
    `PreflightResult`，因此用户不能绕过上一步预检替换程序。
    """

    arguments: tuple[str, ...]
    work_directory: Path
    input_file: Path
    output_file: Path
    log_file: Path
    timeout_seconds: Optional[float] = None
    protected_paths: tuple[Path, ...] = ()
    cleanup_policy: CleanupPolicy = CleanupPolicy.QUARANTINE
    quarantine_directory_name: str = ".failed_artifacts"
    overwrite_output: bool = False

    def __post_init__(self) -> None:
        work_directory = Path(self.work_directory).expanduser().resolve(strict=False)
        object.__setattr__(self, "work_directory", work_directory)
        object.__setattr__(
            self, "input_file", self._resolve_from_workdir(self.input_file, work_directory)
        )
        object.__setattr__(
            self,
            "output_file",
            self._resolve_from_workdir(self.output_file, work_directory),
        )
        object.__setattr__(
            self, "log_file", self._resolve_from_workdir(self.log_file, work_directory)
        )
        object.__setattr__(
            self,
            "protected_paths",
            tuple(
                self._resolve_from_workdir(path, work_directory)
                for path in self.protected_paths
            ),
        )

        if self.timeout_seconds is not None and (
            not isfinite(self.timeout_seconds) or self.timeout_seconds <= 0
        ):
            raise ValueError("运行超时时间必须为大于 0 的有限值")
        quarantine_name = self.quarantine_directory_name
        if (
            not quarantine_name.strip()
            or quarantine_name == ".."
            or Path(quarantine_name).name != quarantine_name
        ):
            raise ValueError("隔离目录必须是工作目录内的单个目录名")
        if any("\x00" in argument for argument in self.arguments):
            raise ValueError("命令参数不能包含空字符")
        if same_file(self.log_file, self.input_file):
            raise ValueError("输入文件和执行日志不能是同一个文件")
        if same_file(self.log_file, self.output_file):
            raise ValueError("输出文件和执行日志不能是同一个文件")

    @staticmethod
    def _resolve_from_workdir(path: Path, work_directory: Path) -> Path:
        path = Path(path).expanduser()
        if not path.is_absolute():
            path = work_directory / path
        return path.resolve(strict=False)


@dataclass(frozen=True)
class ExecutionResult:
    """执行模块返回给链接模块的统一结果。"""

    software: str
    status: ExecutionStatus
    command: tuple[str, ...]
    return_code: Optional[int]
    message: str
    output_file: Path
    log_file: Path
    duration_seconds: float
    affected_files: tuple[Path, ...] = ()

    @property
    def successful(self) -> bool:
        """成功时链接模块可以继续调用后处理模块。"""

        return self.status is ExecutionStatus.SUCCESS


class LocalCalculationRunner:
    """在本地 Linux 环境中执行用户参数指定的专业软件任务。"""

    def run(
        self,
        preflight: PreflightResult,
        request: ExecutionRequest,
        validator: Optional[ResultValidator] = None,
    ) -> ExecutionResult:
        """执行任务、等待完成、验证结果，并根据失败分支清理文件。"""

        started_at = datetime.now().astimezone()
        start_clock = monotonic()
        executable = preflight.executable
        command = (
            (str(executable), *request.arguments) if executable is not None else tuple()
        )
        if executable is not None and any(
            same_file(executable, path) for path in (request.output_file, request.log_file)
        ):
            raise ValueError("输出或执行日志不能覆盖可执行程序")
        if request.log_file.exists() and not request.log_file.is_file():
            raise ValueError(f"执行日志目标不是普通文件：{request.log_file}")

        # 即使链接模块遗漏门禁，执行器也不会运行未通过预检的软件。
        if not preflight.ready or executable is None:
            return self._finish_without_process(
                preflight,
                request,
                ExecutionStatus.PREFLIGHT_REJECTED,
                command,
                f"软件未通过环境预检：{preflight.message}",
                started_at,
                start_clock,
            )

        invalid_reason = self._validate_request(request)
        if invalid_reason is not None:
            return self._finish_without_process(
                preflight,
                request,
                ExecutionStatus.INVALID_REQUEST,
                command,
                invalid_reason,
                started_at,
                start_clock,
            )

        # 只记录直接子项。失败时仅处理本次运行新创建的顶层文件或目录。
        entries_before = set(request.work_directory.iterdir())
        return_code: Optional[int] = None
        status = ExecutionStatus.SUCCESS
        message = "计算正常完成"

        try:
            request.output_file.parent.mkdir(parents=True, exist_ok=True)
            mode = "w" if request.overwrite_output else "x"
            with request.output_file.open(mode, encoding="utf-8") as output_handle:
                process = subprocess.Popen(
                    list(command),
                    cwd=request.work_directory,
                    stdin=subprocess.DEVNULL,
                    stdout=output_handle,
                    stderr=subprocess.STDOUT,
                    # 建立独立进程组，超时时可以同时终止 MPI 等子进程。
                    start_new_session=True,
                )
                try:
                    return_code = process.wait(timeout=request.timeout_seconds)
                except subprocess.TimeoutExpired:
                    self._terminate_process_group(process)
                    return_code = process.returncode
                    status = ExecutionStatus.TIMEOUT
                    message = f"计算超过超时限制：{request.timeout_seconds} 秒"
                except KeyboardInterrupt:
                    self._terminate_process_group(process)
                    raise
        except FileExistsError as error:
            return self._finish_without_process(
                preflight,
                request,
                ExecutionStatus.INVALID_REQUEST,
                command,
                f"输出路径已被占用：{error}",
                started_at,
                start_clock,
            )
        except OSError as error:
            status = ExecutionStatus.START_FAILED
            message = f"无法启动或写入计算任务：{error}"

        if status is ExecutionStatus.SUCCESS and return_code != 0:
            status = ExecutionStatus.PROCESS_FAILED
            message = f"计算进程退出码为 {return_code}"

        if status is ExecutionStatus.SUCCESS:
            validation = (validator or ExitCodeValidator()).validate(
                ValidationContext(
                    software=preflight.software,
                    work_directory=request.work_directory,
                    input_file=request.input_file,
                    output_file=request.output_file,
                    return_code=return_code or 0,
                )
            )
            message = validation.message
            if not validation.success:
                status = ExecutionStatus.VALIDATION_FAILED

        affected_files: tuple[Path, ...] = ()
        if status is not ExecutionStatus.SUCCESS:
            affected_files = self._cleanup_failed_run(request, entries_before)

        result = ExecutionResult(
            software=preflight.software,
            status=status,
            command=command,
            return_code=return_code,
            message=message,
            output_file=request.output_file,
            log_file=request.log_file,
            duration_seconds=monotonic() - start_clock,
            affected_files=affected_files,
        )
        self._write_execution_log(result, request, started_at)
        return result

    @staticmethod
    def _validate_request(request: ExecutionRequest) -> Optional[str]:
        """在创建进程前验证路径，避免覆盖或执行含糊的任务。"""

        if not request.work_directory.is_dir():
            return f"工作目录不存在：{request.work_directory}"
        if not request.input_file.is_file():
            return f"原始输入文件不存在：{request.input_file}"
        if same_file(request.output_file, request.input_file):
            return "输入文件和输出文件不能是同一个文件"
        if request.output_file.exists():
            if not request.output_file.is_file():
                return f"输出目标不是普通文件：{request.output_file}"
            if not request.overwrite_output:
                return f"输出文件已经存在，且未允许覆盖：{request.output_file}"
        if request.cleanup_policy is CleanupPolicy.QUARANTINE:
            quarantine = request.work_directory / request.quarantine_directory_name
            if quarantine.is_symlink() or (quarantine.exists() and not quarantine.is_dir()):
                return f"隔离目标不是工作目录内的普通目录：{quarantine}"
        return None

    def _finish_without_process(
        self,
        preflight: PreflightResult,
        request: ExecutionRequest,
        status: ExecutionStatus,
        command: tuple[str, ...],
        message: str,
        started_at: datetime,
        start_clock: float,
    ) -> ExecutionResult:
        """统一记录未创建进程的拒绝分支。"""

        result = ExecutionResult(
            software=preflight.software,
            status=status,
            command=command,
            return_code=None,
            message=message,
            output_file=request.output_file,
            log_file=request.log_file,
            duration_seconds=monotonic() - start_clock,
        )
        self._write_execution_log(result, request, started_at)
        return result

    @staticmethod
    def _terminate_process_group(process: subprocess.Popen) -> None:
        """超时后先温和终止整个进程组，未退出时再强制终止。"""

        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        except ProcessLookupError:
            process.wait()

    def _cleanup_failed_run(
        self, request: ExecutionRequest, entries_before: set[Path]
    ) -> tuple[Path, ...]:
        """只清理本次新增的顶层条目，并始终保护输入、输出和日志。"""

        if request.cleanup_policy is CleanupPolicy.KEEP:
            return ()

        protected = {
            request.input_file,
            request.output_file,
            request.log_file,
            *request.protected_paths,
        }
        entries_after = set(request.work_directory.iterdir())
        candidates = sorted(entries_after - entries_before, key=lambda path: path.name)
        candidates = [
            path for path in candidates if not self._is_protected(path, protected)
        ]
        if not candidates:
            return ()

        affected: list[Path] = []
        if request.cleanup_policy is CleanupPolicy.DELETE:
            for path in candidates:
                if path.is_dir() and not path.is_symlink():
                    shutil.rmtree(path)
                else:
                    path.unlink(missing_ok=True)
                affected.append(path)
            return tuple(affected)

        quarantine = request.work_directory / request.quarantine_directory_name
        if quarantine.is_symlink():
            return ()
        quarantine.mkdir(parents=True, exist_ok=True)
        for path in candidates:
            destination = self._unique_destination(quarantine / path.name)
            shutil.move(str(path), str(destination))
            affected.append(destination)
        return tuple(affected)

    @staticmethod
    def _is_protected(path: Path, protected: set[Path]) -> bool:
        """保护指定文件、保护目录及包含保护文件的父目录。"""

        resolved = path.resolve(strict=False)
        for protected_path in protected:
            protected_resolved = protected_path.resolve(strict=False)
            if (
                resolved == protected_resolved
                or resolved in protected_resolved.parents
                or protected_resolved in resolved.parents
            ):
                return True
        return False

    @staticmethod
    def _unique_destination(destination: Path) -> Path:
        """隔离目录存在同名文件时添加序号，避免覆盖诊断现场。"""

        if not (destination.exists() or destination.is_symlink()):
            return destination
        counter = 1
        while True:
            candidate = destination.with_name(f"{destination.name}.{counter}")
            if not (candidate.exists() or candidate.is_symlink()):
                return candidate
            counter += 1

    @staticmethod
    def _write_execution_log(
        result: ExecutionResult, request: ExecutionRequest, started_at: datetime
    ) -> None:
        """为成功或失败分支写入独立执行日志。"""

        request.log_file.parent.mkdir(parents=True, exist_ok=True)
        affected = (
            "无"
            if not result.affected_files
            else "\n".join(f"  - {path}" for path in result.affected_files)
        )
        command_text = shlex.join(result.command) if result.command else "未执行"
        report = "\n".join(
            (
                "本地计算执行报告",
                f"软件：{result.software}",
                f"状态：{result.status.value}",
                f"开始时间：{started_at.isoformat(timespec='seconds')}",
                f"耗时（秒）：{result.duration_seconds:.3f}",
                f"工作目录：{request.work_directory}",
                f"输入文件：{request.input_file}",
                f"输出文件：{request.output_file}",
                f"命令：{command_text}",
                f"退出码：{result.return_code if result.return_code is not None else '无'}",
                f"说明：{result.message}",
                f"清理策略：{request.cleanup_policy.value}",
                "清理或隔离的文件：",
                affected,
                "",
            )
        )
        request.log_file.write_text(report, encoding="utf-8")
