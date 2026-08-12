"""通过 VMD 导出 Tachyon 场景，并可选调用 Tachyon 渲染图片。"""

from __future__ import annotations

import os
import shlex
import shutil
import signal
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from time import monotonic
from typing import Optional, Protocol


class VmdVisualizationStatus(str, Enum):
    """VMD 可视化阶段的标准状态。"""

    SUCCESS = "success"
    SCENE_EXPORTED = "scene_exported"
    VMD_NOT_FOUND = "vmd_not_found"
    INVALID_REQUEST = "invalid_request"
    START_FAILED = "start_failed"
    TIMEOUT = "timeout"
    VMD_FAILED = "vmd_failed"
    SCENE_MISSING = "scene_missing"
    TACHYON_FAILED = "tachyon_failed"
    IMAGE_MISSING = "image_missing"


@dataclass(frozen=True)
class VmdScriptContext:
    """VMD 脚本提供器可读取的上下文。"""

    structure_file: Path
    scene_file: Path
    image_file: Path
    work_directory: Path
    resolution: tuple[int, int]


class VmdScriptProvider(Protocol):
    """用户自定义 VMD 脚本或未来 LLM 参数层都应实现的接口。"""

    def provide(self, context: VmdScriptContext) -> str:
        """返回可直接传给 VMD 的 Tcl 脚本文本。"""


@dataclass(frozen=True)
class BasicVmdScriptProvider:
    """安全的基础 VMD 脚本模板，适合结构文件快速出图。"""

    representation: str = "Licorice 0.200000 12.000000 12.000000"
    color_method: str = "Name"
    material: str = "Opaque"
    background: str = "white"

    def provide(self, context: VmdScriptContext) -> str:
        width, height = context.resolution
        return "\n".join(
            (
                f"mol new {_tcl_quote(context.structure_file)} waitfor all",
                "display projection Orthographic",
                f"display resize {width} {height}",
                "axes location Off",
                f"color Display Background {self.background}",
                "mol delrep 0 top",
                f"mol representation {self.representation}",
                f"mol color {self.color_method}",
                "mol selection all",
                f"mol material {self.material}",
                "mol addrep top",
                f"render Tachyon {_tcl_quote(context.scene_file)}",
                "quit",
                "",
            )
        )


@dataclass(frozen=True)
class VmdVisualizationRequest:
    """一次 VMD 到 Tachyon 的可视化请求。

    ``startup_commands`` 会被注入本次 Tcl 脚本，不会修改用户的 ``.vmdrc``。
    ``expected_vmdrc_content`` 仅作为旧调用方兼容别名保留。
    """

    structure_file: Path
    work_directory: Path
    script_file: Path
    scene_file: Path
    image_file: Path
    log_file: Path
    script_provider: VmdScriptProvider = field(default_factory=BasicVmdScriptProvider)
    vmd_executable: Optional[Path] = None
    tachyon_executable: Optional[Path] = None
    vmdrc_path: Optional[Path] = None
    expected_vmdrc_content: Optional[str] = None
    startup_commands: Optional[str] = None
    resolution: tuple[int, int] = (1600, 1200)
    timeout_seconds: Optional[float] = 300.0
    overwrite_outputs: bool = False

    def __post_init__(self) -> None:
        work_directory = Path(self.work_directory).expanduser().resolve(strict=False)

        def resolve_from_workdir(path: Path) -> Path:
            candidate = Path(path).expanduser()
            if not candidate.is_absolute():
                candidate = work_directory / candidate
            return candidate.resolve(strict=False)

        object.__setattr__(self, "work_directory", work_directory)
        object.__setattr__(
            self,
            "structure_file",
            Path(self.structure_file).expanduser().resolve(strict=False),
        )
        object.__setattr__(self, "script_file", resolve_from_workdir(self.script_file))
        object.__setattr__(self, "scene_file", resolve_from_workdir(self.scene_file))
        object.__setattr__(self, "image_file", resolve_from_workdir(self.image_file))
        object.__setattr__(self, "log_file", resolve_from_workdir(self.log_file))
        if self.vmd_executable is not None:
            object.__setattr__(
                self,
                "vmd_executable",
                Path(self.vmd_executable).expanduser().resolve(strict=False),
            )
        if self.tachyon_executable is not None:
            object.__setattr__(
                self,
                "tachyon_executable",
                Path(self.tachyon_executable).expanduser().resolve(strict=False),
            )
        object.__setattr__(
            self,
            "vmdrc_path",
            Path(self.vmdrc_path or Path.home() / ".vmdrc")
            .expanduser()
            .resolve(strict=False),
        )

        outputs = (self.script_file, self.scene_file, self.image_file, self.log_file)
        if len(set(outputs)) != len(outputs):
            raise ValueError("VMD 脚本、场景、图片和日志路径必须互不相同")
        for path in outputs:
            try:
                path.relative_to(work_directory)
            except ValueError as error:
                raise ValueError(f"VMD 产物必须位于工作目录内：{path}") from error
            if path == self.structure_file:
                raise ValueError("VMD 产物不能覆盖结构输入文件")

        width, height = self.resolution
        if width <= 0 or height <= 0:
            raise ValueError("VMD 渲染分辨率必须大于 0")
        if self.timeout_seconds is not None and self.timeout_seconds <= 0:
            raise ValueError("VMD 可视化超时时间必须大于 0")
        if (
            self.startup_commands is not None
            and self.expected_vmdrc_content is not None
        ):
            raise ValueError("startup_commands 与 expected_vmdrc_content 不能同时提供")


@dataclass(frozen=True)
class VmdVisualizationResult:
    """VMD 可视化模块返回给报告或界面层的数据契约。"""

    status: VmdVisualizationStatus
    structure_file: Path
    script_file: Path
    scene_file: Path
    image_file: Path
    log_file: Path
    vmd_command: tuple[str, ...]
    tachyon_command: tuple[str, ...]
    message: str
    duration_seconds: float
    vmd_return_code: Optional[int] = None
    tachyon_return_code: Optional[int] = None
    vmdrc_updated: bool = False

    @property
    def successful(self) -> bool:
        return self.status in (
            VmdVisualizationStatus.SUCCESS,
            VmdVisualizationStatus.SCENE_EXPORTED,
        )

    @property
    def rendered(self) -> bool:
        return self.status is VmdVisualizationStatus.SUCCESS


class VmdTachyonRenderer:
    """调用 VMD 生成 Tachyon 场景文件，再按需调用 Tachyon 渲染图片。"""

    def render(self, request: VmdVisualizationRequest) -> VmdVisualizationResult:
        started_at = datetime.now().astimezone()
        start_clock = monotonic()
        request.work_directory.mkdir(parents=True, exist_ok=True)

        vmd_executable = self._find_executable(request.vmd_executable, ("vmd",))
        if vmd_executable is None:
            return self._finish(
                request,
                VmdVisualizationStatus.VMD_NOT_FOUND,
                (),
                (),
                "未找到 VMD 可执行程序",
                started_at,
                start_clock,
            )

        invalid_reason = self._validate_request(request)
        if invalid_reason is not None:
            return self._finish(
                request,
                VmdVisualizationStatus.INVALID_REQUEST,
                (str(vmd_executable),),
                (),
                invalid_reason,
                started_at,
                start_clock,
            )

        self._prepare_outputs(request)
        script = request.script_provider.provide(
            VmdScriptContext(
                structure_file=request.structure_file,
                scene_file=request.scene_file,
                image_file=request.image_file,
                work_directory=request.work_directory,
                resolution=request.resolution,
            )
        )
        startup_commands = request.startup_commands or request.expected_vmdrc_content
        if startup_commands:
            script = startup_commands.rstrip() + "\n" + script
        request.script_file.parent.mkdir(parents=True, exist_ok=True)
        request.script_file.write_text(script, encoding="utf-8")

        vmd_command = (
            str(vmd_executable),
            "-dispdev",
            "text",
            "-e",
            str(request.script_file),
        )
        status = VmdVisualizationStatus.SUCCESS
        message = "VMD 场景导出完成"
        vmd_return_code: Optional[int] = None
        tachyon_return_code: Optional[int] = None
        log_parts: list[str] = []

        try:
            vmd_completed = self._run_command(vmd_command, request)
            vmd_return_code = vmd_completed.returncode
            log_parts.append("VMD 输出：\n" + (vmd_completed.stdout.rstrip() or "无"))
        except subprocess.TimeoutExpired:
            status = VmdVisualizationStatus.TIMEOUT
            message = f"VMD 可视化超过超时限制：{request.timeout_seconds} 秒"
        except OSError as error:
            status = VmdVisualizationStatus.START_FAILED
            message = f"无法启动 VMD：{error}"

        if status is VmdVisualizationStatus.SUCCESS and vmd_return_code != 0:
            status = VmdVisualizationStatus.VMD_FAILED
            message = f"VMD 退出码为 {vmd_return_code}"

        if status is VmdVisualizationStatus.SUCCESS and not request.scene_file.is_file():
            status = VmdVisualizationStatus.SCENE_MISSING
            message = f"VMD 未生成 Tachyon 场景文件：{request.scene_file}"

        tachyon_command: tuple[str, ...] = ()
        if status is VmdVisualizationStatus.SUCCESS:
            tachyon_executable = self._find_executable(
                request.tachyon_executable,
                ("tachyon", "tachyon_LINUXAMD64", "tachyon_MACOSXX86_64"),
            )
            if tachyon_executable is None:
                status = VmdVisualizationStatus.SCENE_EXPORTED
                message = "已导出 Tachyon 场景文件；未找到 Tachyon，停止图片渲染"
            else:
                tachyon_command = (
                    str(tachyon_executable),
                    str(request.scene_file),
                    "-res",
                    str(request.resolution[0]),
                    str(request.resolution[1]),
                    "-o",
                    str(request.image_file),
                )
                try:
                    tachyon_completed = self._run_command(tachyon_command, request)
                    tachyon_return_code = tachyon_completed.returncode
                    log_parts.append(
                        "Tachyon 输出：\n"
                        + (tachyon_completed.stdout.rstrip() or "无")
                    )
                except subprocess.TimeoutExpired:
                    status = VmdVisualizationStatus.TIMEOUT
                    message = f"Tachyon 渲染超过超时限制：{request.timeout_seconds} 秒"
                except OSError as error:
                    status = VmdVisualizationStatus.START_FAILED
                    message = f"无法启动 Tachyon：{error}"

                if status is VmdVisualizationStatus.SUCCESS and tachyon_return_code != 0:
                    status = VmdVisualizationStatus.TACHYON_FAILED
                    message = f"Tachyon 退出码为 {tachyon_return_code}"
                if (
                    status is VmdVisualizationStatus.SUCCESS
                    and not request.image_file.is_file()
                ):
                    status = VmdVisualizationStatus.IMAGE_MISSING
                    message = f"Tachyon 未生成图片：{request.image_file}"
                if status is VmdVisualizationStatus.SUCCESS:
                    message = "VMD 场景导出和 Tachyon 图片渲染完成"

        return self._finish(
            request,
            status,
            vmd_command,
            tachyon_command,
            message,
            started_at,
            start_clock,
            vmd_return_code,
            tachyon_return_code,
            False,
            "\n\n".join(log_parts),
        )

    @staticmethod
    def _find_executable(
        explicit: Optional[Path], candidates: tuple[str, ...]
    ) -> Optional[Path]:
        if explicit is not None:
            return explicit if explicit.is_file() and os.access(explicit, os.X_OK) else None
        for candidate in candidates:
            located = shutil.which(candidate)
            if located is not None:
                path = Path(located).resolve()
                if path.is_file() and os.access(path, os.X_OK):
                    return path
        return None

    @staticmethod
    def _validate_request(request: VmdVisualizationRequest) -> Optional[str]:
        if not request.structure_file.is_file():
            return f"VMD 结构文件不存在：{request.structure_file}"
        protected_outputs = (
            request.script_file,
            request.scene_file,
            request.image_file,
            request.log_file,
        )
        directories = [
            path for path in protected_outputs if path.exists() and path.is_dir()
        ]
        if directories:
            return "VMD 产物路径不能是目录：" + ", ".join(
                str(path) for path in directories
            )
        if not request.overwrite_outputs:
            existing = [path for path in protected_outputs if path.exists()]
            if existing:
                return "VMD 输出已经存在，且未允许覆盖：" + ", ".join(
                    str(path) for path in existing
                )
        return None

    @staticmethod
    def _prepare_outputs(request: VmdVisualizationRequest) -> None:
        """覆盖模式先清除旧产物，确保场景和图片来自本次运行。"""

        if not request.overwrite_outputs:
            return
        for path in (
            request.script_file,
            request.scene_file,
            request.image_file,
            request.log_file,
        ):
            if path.exists() or path.is_symlink():
                path.unlink()

    def _run_command(
        self, command: tuple[str, ...], request: VmdVisualizationRequest
    ) -> subprocess.CompletedProcess[str]:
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
            stdout, _ = process.communicate(timeout=request.timeout_seconds)
        except subprocess.TimeoutExpired:
            self._terminate_process_group(process)
            raise
        return subprocess.CompletedProcess(command, process.returncode, stdout, None)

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

    @staticmethod
    def _finish(
        request: VmdVisualizationRequest,
        status: VmdVisualizationStatus,
        vmd_command: tuple[str, ...],
        tachyon_command: tuple[str, ...],
        message: str,
        started_at: datetime,
        start_clock: float,
        vmd_return_code: Optional[int] = None,
        tachyon_return_code: Optional[int] = None,
        vmdrc_updated: bool = False,
        tool_output: str = "",
    ) -> VmdVisualizationResult:
        duration = monotonic() - start_clock
        result = VmdVisualizationResult(
            status=status,
            structure_file=request.structure_file,
            script_file=request.script_file,
            scene_file=request.scene_file,
            image_file=request.image_file,
            log_file=request.log_file,
            vmd_command=vmd_command,
            tachyon_command=tachyon_command,
            message=message,
            duration_seconds=duration,
            vmd_return_code=vmd_return_code,
            tachyon_return_code=tachyon_return_code,
            vmdrc_updated=vmdrc_updated,
        )
        if request.log_file.exists() and not request.overwrite_outputs:
            return result
        request.log_file.parent.mkdir(parents=True, exist_ok=True)
        report = "\n".join(
            (
                "VMD Tachyon 可视化报告",
                f"状态：{result.status.value}",
                f"开始时间：{started_at.isoformat(timespec='seconds')}",
                f"耗时（秒）：{result.duration_seconds:.3f}",
                f"结构文件：{result.structure_file}",
                f"VMD 脚本：{result.script_file}",
                f"Tachyon 场景：{result.scene_file}",
                f"图片文件：{result.image_file}",
                f"用户 .vmdrc 已修改：{'是' if result.vmdrc_updated else '否'}",
                "启动命令已注入："
                + (
                    "是"
                    if (request.startup_commands or request.expected_vmdrc_content)
                    else "否"
                ),
                f"VMD 命令：{shlex.join(result.vmd_command) if result.vmd_command else '无'}",
                f"Tachyon 命令：{shlex.join(result.tachyon_command) if result.tachyon_command else '无'}",
                f"VMD 退出码：{result.vmd_return_code if result.vmd_return_code is not None else '无'}",
                f"Tachyon 退出码：{result.tachyon_return_code if result.tachyon_return_code is not None else '无'}",
                f"说明：{result.message}",
                "",
                "工具输出：",
                tool_output.rstrip() or "无",
                "",
            )
        )
        request.log_file.write_text(report, encoding="utf-8")
        return result


def _tcl_quote(value: Path) -> str:
    text = str(value)
    escaped = (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("$", "\\$")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )
    return f'"{escaped}"'
