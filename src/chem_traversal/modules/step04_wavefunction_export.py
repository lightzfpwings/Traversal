"""计算完成后的文本波函数导出与基础校验。"""

from __future__ import annotations

import os
import shlex
import shutil
import signal
import subprocess
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from time import monotonic
from typing import Optional

from .step03_local_execution import ExecutionResult


class WavefunctionFormat(str, Enum):
    """当前后处理流水线支持的文本波函数格式。"""

    WFX = "wfx"
    WFN = "wfn"
    MOLDEN = "molden"
    FCHK = "fchk"
    MWFN = "mwfn"


class WavefunctionExportStatus(str, Enum):
    """波函数导出的标准状态。"""

    SUCCESS = "success"
    CALCULATION_REJECTED = "calculation_rejected"
    INVALID_REQUEST = "invalid_request"
    TOOL_NOT_FOUND = "tool_not_found"
    START_FAILED = "start_failed"
    TIMEOUT = "timeout"
    PROCESS_FAILED = "process_failed"
    OUTPUT_MISSING = "output_missing"
    VALIDATION_FAILED = "validation_failed"


@dataclass(frozen=True)
class WavefunctionValidationResult:
    """文本波函数文件的轻量校验结果。"""

    valid: bool
    message: str
    detected_format: Optional[WavefunctionFormat] = None


class WavefunctionFileValidator:
    """检查文件存在性、格式标志和最低有效内容。

    这里只做廉价的结构检查。完整的基组、轨道和占据数一致性应交给
    Multiwfn 的实际读取过程确认。
    """

    _MARKERS = {
        WavefunctionFormat.WFX: ("<Number of Nuclei>", "<Nuclear Names>"),
        WavefunctionFormat.WFN: ("CENTRE ASSIGNMENTS", "TYPE ASSIGNMENTS"),
        WavefunctionFormat.MOLDEN: ("[Molden Format]", "[Atoms]"),
        WavefunctionFormat.FCHK: ("Number of atoms",),
        WavefunctionFormat.MWFN: ("Wfntype=", "Ncenter="),
    }

    def validate(
        self, path: Path, expected_format: WavefunctionFormat
    ) -> WavefunctionValidationResult:
        path = Path(path).expanduser().resolve(strict=False)
        if not path.is_file():
            return WavefunctionValidationResult(False, f"波函数文件不存在：{path}")
        try:
            if path.stat().st_size == 0:
                return WavefunctionValidationResult(False, f"波函数文件为空：{path}")
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            return WavefunctionValidationResult(False, f"无法读取波函数文件：{error}")

        markers = self._MARKERS[expected_format]
        if not any(marker.lower() in content.lower() for marker in markers):
            expected = " 或 ".join(markers)
            return WavefunctionValidationResult(
                False,
                f"文件中未发现 {expected_format.value} 格式标志：{expected}",
            )
        return WavefunctionValidationResult(
            True,
            f"{expected_format.value} 文件基础校验通过",
            expected_format,
        )


@dataclass(frozen=True)
class WavefunctionExportRequest:
    """一次外部转换工具调用。

    `generated_file` 是转换工具实际生成的文件；`output_file` 是工作流最终
    保存的标准路径。二者不同时会在转换成功后移动文件。
    """

    calculation_result: ExecutionResult
    source_file: Path
    output_file: Path
    wavefunction_format: WavefunctionFormat
    executable: Path
    arguments: tuple[str, ...]
    generated_file: Optional[Path] = None
    work_directory: Optional[Path] = None
    log_file: Optional[Path] = None
    timeout_seconds: Optional[float] = 120.0
    overwrite_output: bool = False
    overwrite_log: bool = False

    def __post_init__(self) -> None:
        source_file = Path(self.source_file).expanduser().resolve(strict=False)
        work_directory = (
            Path(self.work_directory).expanduser().resolve(strict=False)
            if self.work_directory is not None
            else source_file.parent
        )

        def resolve_from_workdir(path: Path) -> Path:
            candidate = Path(path).expanduser()
            if not candidate.is_absolute():
                candidate = work_directory / candidate
            return candidate.resolve(strict=False)

        output_file = resolve_from_workdir(self.output_file)
        generated_file = resolve_from_workdir(self.generated_file or output_file)
        log_file = resolve_from_workdir(
            self.log_file or output_file.with_suffix(f"{output_file.suffix}.export.log")
        )

        object.__setattr__(self, "source_file", source_file)
        object.__setattr__(self, "work_directory", work_directory)
        object.__setattr__(self, "output_file", output_file)
        object.__setattr__(self, "generated_file", generated_file)
        object.__setattr__(self, "log_file", log_file)
        object.__setattr__(
            self, "executable", Path(self.executable).expanduser().resolve(strict=False)
        )

        for label, path in (
            ("目标波函数文件", output_file),
            ("转换工具生成文件", generated_file),
            ("波函数导出日志", log_file),
        ):
            try:
                path.relative_to(work_directory)
            except ValueError as error:
                raise ValueError(f"{label}必须位于工作目录内：{path}") from error
        if source_file in (output_file, generated_file, log_file):
            raise ValueError("源波函数文件不能与输出、生成文件或日志使用同一路径")
        if log_file in (output_file, generated_file):
            raise ValueError("波函数导出日志不能与输出或生成文件使用同一路径")

        if self.timeout_seconds is not None and self.timeout_seconds <= 0:
            raise ValueError("波函数导出超时时间必须大于 0")
        if any("\x00" in argument for argument in self.arguments):
            raise ValueError("转换工具参数不能包含空字符")


@dataclass(frozen=True)
class WavefunctionExportResult:
    """波函数导出模块传递给分析模块的数据契约。"""

    status: WavefunctionExportStatus
    wavefunction_format: WavefunctionFormat
    source_file: Path
    output_file: Path
    log_file: Path
    command: tuple[str, ...]
    return_code: Optional[int]
    message: str
    duration_seconds: float

    @property
    def successful(self) -> bool:
        return self.status is WavefunctionExportStatus.SUCCESS


class WavefunctionExporter:
    """执行受控的外部波函数转换并校验生成文件。"""

    def export(
        self,
        request: WavefunctionExportRequest,
        validator: Optional[WavefunctionFileValidator] = None,
    ) -> WavefunctionExportResult:
        started_at = datetime.now().astimezone()
        start_clock = monotonic()
        command = (str(request.executable), *request.arguments)

        if not request.calculation_result.successful:
            return self._finish(
                request,
                WavefunctionExportStatus.CALCULATION_REJECTED,
                command,
                None,
                "原计算未成功，拒绝导出波函数",
                started_at,
                start_clock,
            )

        invalid_reason = self._validate_request(request)
        if invalid_reason is not None:
            return self._finish(
                request,
                WavefunctionExportStatus.INVALID_REQUEST,
                command,
                None,
                invalid_reason,
                started_at,
                start_clock,
            )

        if not request.executable.is_file() or not os.access(request.executable, os.X_OK):
            return self._finish(
                request,
                WavefunctionExportStatus.TOOL_NOT_FOUND,
                command,
                None,
                f"转换工具不存在或不可执行：{request.executable}",
                started_at,
                start_clock,
            )

        self._prepare_outputs(request)
        request.output_file.parent.mkdir(parents=True, exist_ok=True)
        return_code: Optional[int] = None
        tool_output = ""
        status = WavefunctionExportStatus.SUCCESS
        message = "转换工具执行完成"
        try:
            process = subprocess.Popen(
                list(command),
                cwd=request.work_directory,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
            )
            try:
                tool_output, _ = process.communicate(timeout=request.timeout_seconds)
                return_code = process.returncode
            except subprocess.TimeoutExpired:
                self._terminate_process_group(process)
                tool_output, _ = process.communicate()
                return_code = process.returncode
                status = WavefunctionExportStatus.TIMEOUT
                message = f"波函数导出超过超时限制：{request.timeout_seconds} 秒"
        except OSError as error:
            status = WavefunctionExportStatus.START_FAILED
            message = f"无法启动波函数转换工具：{error}"

        if status is WavefunctionExportStatus.SUCCESS and return_code != 0:
            status = WavefunctionExportStatus.PROCESS_FAILED
            message = f"波函数转换工具退出码为 {return_code}"

        if status is WavefunctionExportStatus.SUCCESS:
            generated_file = request.generated_file
            if generated_file is None or not generated_file.is_file():
                status = WavefunctionExportStatus.OUTPUT_MISSING
                message = f"转换工具未生成预期文件：{generated_file}"
            elif generated_file != request.output_file:
                if request.output_file.exists():
                    request.output_file.unlink()
                shutil.move(str(generated_file), str(request.output_file))

        if status is WavefunctionExportStatus.SUCCESS:
            validation = (validator or WavefunctionFileValidator()).validate(
                request.output_file, request.wavefunction_format
            )
            if validation.valid:
                message = validation.message
            else:
                status = WavefunctionExportStatus.VALIDATION_FAILED
                message = validation.message

        return self._finish(
            request,
            status,
            command,
            return_code,
            message,
            started_at,
            start_clock,
            tool_output,
        )

    @staticmethod
    def _validate_request(request: WavefunctionExportRequest) -> Optional[str]:
        if not request.work_directory or not request.work_directory.is_dir():
            return f"波函数导出工作目录不存在：{request.work_directory}"
        if not request.source_file.is_file():
            return f"原生波函数文件不存在：{request.source_file}"
        generated_file = request.generated_file
        assert generated_file is not None
        for label, path in (
            ("目标波函数文件", request.output_file),
            ("转换工具生成文件", generated_file),
        ):
            if path.exists() and path.is_dir():
                return f"{label}路径不能是目录：{path}"
            if path.exists() and not request.overwrite_output:
                return f"{label}已经存在，且未允许覆盖：{path}"
        if request.log_file.exists() and request.log_file.is_dir():
            return f"波函数导出日志路径不能是目录：{request.log_file}"
        if request.log_file.exists() and not request.overwrite_log:
            return f"波函数导出日志已经存在，且未允许覆盖：{request.log_file}"
        return None

    @staticmethod
    def _prepare_outputs(request: WavefunctionExportRequest) -> None:
        """显式覆盖时先移除旧文件，确保后续校验只接受本次产物。"""

        if not request.overwrite_output:
            return
        generated_file = request.generated_file
        assert generated_file is not None
        for path in {request.output_file, generated_file}:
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
        request: WavefunctionExportRequest,
        status: WavefunctionExportStatus,
        command: tuple[str, ...],
        return_code: Optional[int],
        message: str,
        started_at: datetime,
        start_clock: float,
        tool_output: str = "",
    ) -> WavefunctionExportResult:
        result = WavefunctionExportResult(
            status=status,
            wavefunction_format=request.wavefunction_format,
            source_file=request.source_file,
            output_file=request.output_file,
            log_file=request.log_file,
            command=command,
            return_code=return_code,
            message=message,
            duration_seconds=monotonic() - start_clock,
        )
        self._write_log(result, request, started_at, tool_output)
        return result

    @staticmethod
    def _write_log(
        result: WavefunctionExportResult,
        request: WavefunctionExportRequest,
        started_at: datetime,
        tool_output: str,
    ) -> None:
        if result.log_file.exists() and not request.overwrite_log:
            return
        result.log_file.parent.mkdir(parents=True, exist_ok=True)
        report = "\n".join(
            (
                "文本波函数导出报告",
                f"状态：{result.status.value}",
                f"格式：{result.wavefunction_format.value}",
                f"开始时间：{started_at.isoformat(timespec='seconds')}",
                f"耗时（秒）：{result.duration_seconds:.3f}",
                f"源文件：{result.source_file}",
                f"目标文件：{result.output_file}",
                f"命令：{shlex.join(result.command)}",
                f"退出码：{result.return_code if result.return_code is not None else '无'}",
                f"说明：{result.message}",
                "",
                "转换工具输出：",
                tool_output.rstrip() or "无",
                "",
            )
        )
        result.log_file.write_text(report, encoding="utf-8")


class OrcaWavefunctionExportFactory:
    """为 ORCA 的官方转换工具构造标准导出请求。"""

    @staticmethod
    def molden(
        calculation_result: ExecutionResult,
        gbw_file: Path,
        output_file: Path,
        orca_2mkl: Path,
        **kwargs: object,
    ) -> WavefunctionExportRequest:
        gbw_file = Path(gbw_file)
        base_name = gbw_file.stem
        return WavefunctionExportRequest(
            calculation_result=calculation_result,
            source_file=gbw_file,
            output_file=output_file,
            wavefunction_format=WavefunctionFormat.MOLDEN,
            executable=orca_2mkl,
            arguments=(base_name, "-molden"),
            generated_file=gbw_file.parent / f"{base_name}.molden.input",
            **kwargs,
        )

    @staticmethod
    def aim(
        calculation_result: ExecutionResult,
        gbw_file: Path,
        output_file: Path,
        orca_2aim: Path,
        wavefunction_format: WavefunctionFormat = WavefunctionFormat.WFX,
        **kwargs: object,
    ) -> WavefunctionExportRequest:
        if wavefunction_format not in (
            WavefunctionFormat.WFX,
            WavefunctionFormat.WFN,
        ):
            raise ValueError("orca_2aim 只用于 WFX 或 WFN 导出")
        gbw_file = Path(gbw_file)
        base_name = gbw_file.stem
        return WavefunctionExportRequest(
            calculation_result=calculation_result,
            source_file=gbw_file,
            output_file=output_file,
            wavefunction_format=wavefunction_format,
            executable=orca_2aim,
            arguments=(base_name,),
            generated_file=gbw_file.parent
            / f"{base_name}.{wavefunction_format.value}",
            **kwargs,
        )
