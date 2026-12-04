"""本地计算软件环境预检模块。"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Optional, TextIO

from ._paths import same_file


class PreflightStatus(str, Enum):
    """环境预检可能产生的标准状态。"""

    READY = "ready"
    NOT_FOUND = "not_found"
    NOT_EXECUTABLE = "not_executable"
    VERSION_CHECK_FAILED = "version_check_failed"


@dataclass(frozen=True)
class SoftwareSpec:
    """一个计算软件在本地环境中的识别规则。

    Attributes:
        name: 软件的标准名称。
        executable_candidates: 按优先级排列的常见可执行程序名称。
        version_args: 安全的版本查询参数；None 表示默认不运行程序探测版本。
        version_pattern: 可选的版本横幅正则表达式。
        accepted_version_return_codes: 版本横幅匹配时可接受的探测退出码。
    """

    name: str
    executable_candidates: tuple[str, ...]
    version_args: Optional[tuple[str, ...]] = None
    version_pattern: Optional[str] = None
    accepted_version_return_codes: tuple[int, ...] = (0,)


# 软件名称与命令候选项集中维护。新增软件时，不需要修改预检算法。
KNOWN_SOFTWARE: dict[str, SoftwareSpec] = {
    # ORCA 6.1.1 会显示版本横幅，但把 --version 当作输入文件并返回 2。
    # 退出码 2 只适用于识别到这一特定版本探测行为。
    "orca": SoftwareSpec(
        "orca",
        ("orca",),
        ("--version",),
        r"^[ \t]*Program Version[ \t]+\d+(?:\.\d+)+(?:[ \t]*-[ \t]*[A-Za-z]+)?"
        r"(?=[ \t]*-?[ \t]*$)",
        (0, 2),
    ),
    "gaussian16": SoftwareSpec("gaussian16", ("g16",)),
    "cp2k": SoftwareSpec(
        "cp2k",
        ("cp2k.psmp", "cp2k.popt", "cp2k.ssmp", "cp2k.sopt", "cp2k"),
        ("--version",),
    ),
    "vasp": SoftwareSpec("vasp", ("vasp_std", "vasp_gam", "vasp_ncl")),
    # Multiwfn 启动后通常进入交互界面，默认只检查路径和执行权限。
    "multiwfn": SoftwareSpec("multiwfn", ("Multiwfn", "multiwfn")),
}


@dataclass(frozen=True)
class PreflightConfig:
    """一次本地软件预检的配置。"""

    software: str
    # 显式路径的优先级高于 PATH，例如 /opt/orca/orca。
    executable: Optional[Path] = None
    # 默认关闭进程探测，避免某些软件命令直接启动正式计算。
    check_version: bool = False
    # 允许调用者覆盖预设的版本参数。
    version_args: Optional[tuple[str, ...]] = None
    timeout_seconds: float = 10.0

    def __post_init__(self) -> None:
        normalized_name = self.software.strip().lower()
        if normalized_name not in KNOWN_SOFTWARE:
            supported = ", ".join(sorted(KNOWN_SOFTWARE))
            raise ValueError(f"不支持的软件：{self.software}；当前支持：{supported}")
        if not isfinite(self.timeout_seconds) or self.timeout_seconds <= 0:
            raise ValueError("超时时间必须为大于 0 的有限值")

        object.__setattr__(self, "software", normalized_name)
        if self.executable is not None:
            object.__setattr__(self, "executable", Path(self.executable).expanduser())


@dataclass(frozen=True)
class PreflightResult:
    """预检结果，也是后续本地调度模块的输入依据。"""

    software: str
    status: PreflightStatus
    executable: Optional[Path]
    message: str
    version_output: Optional[str] = None

    @property
    def ready(self) -> bool:
        """只有 READY 状态才允许进入后续任务构建和调度。"""

        return self.status is PreflightStatus.READY


class PreflightFailedError(RuntimeError):
    """预检门禁未通过，用于立即阻止后续模块执行。"""

    def __init__(self, failed_results: list[PreflightResult], log_path: Path) -> None:
        self.failed_results = failed_results
        self.log_path = log_path
        super().__init__(f"环境预检失败，错误报告已写入：{log_path}")


class PreflightGate:
    """展示、记录预检错误，并决定工作流是否可以继续。"""

    def require_ready(
        self,
        results: list[PreflightResult],
        log_path: Path,
        output: Optional[TextIO] = None,
        *,
        protected_paths: tuple[Path, ...] = (),
    ) -> None:
        """要求所有结果通过，否则记录日志并抛出专用异常。

        如果本次全部通过且存在上一次的错误日志，会将 `xxx.log` 原子重命名为
        `xxx.log.back`。Linux 上使用 os.replace 可以覆盖更早的备份，确保当前
        `.log` 始终只代表最近一次尚未解决的错误。
        """

        log_path = Path(log_path).expanduser().resolve(strict=False)
        backup_path = log_path.with_name(f"{log_path.name}.back")
        protected = (
            *protected_paths,
            *(result.executable for result in results if result.executable is not None),
        )
        for path in protected:
            resolved = path.expanduser().resolve(strict=False)
            if same_file(log_path, resolved) or same_file(backup_path, resolved):
                raise ValueError(f"预检日志或备份不能使用同一路径：{resolved}")
        failed_results = [result for result in results if not result.ready]

        if failed_results:
            report = self._build_failure_report(failed_results)
            self._write_log(log_path, report)
            # 错误默认展示到 stderr，使正常输出和错误输出可以分别重定向。
            print(report, file=output or sys.stderr, end="")
            raise PreflightFailedError(failed_results, log_path)

        if log_path.exists():
            os.replace(log_path, backup_path)

    @staticmethod
    def _build_failure_report(failed_results: list[PreflightResult]) -> str:
        """将结构化错误结果转换成人和日志工具都容易阅读的文本。"""

        lines = [
            "环境预检失败",
            f"检查时间：{datetime.now().astimezone().isoformat(timespec='seconds')}",
            f"失败项目数：{len(failed_results)}",
            "",
        ]
        for result in failed_results:
            lines.extend(
                (
                    f"软件：{result.software}",
                    f"状态：{result.status.value}",
                    f"程序：{result.executable or '未找到'}",
                    f"说明：{result.message}",
                )
            )
            if result.version_output:
                lines.append(f"探测输出：{result.version_output}")
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    @staticmethod
    def _write_log(log_path: Path, report: str) -> None:
        """创建日志目录并覆盖当前错误日志，避免混入已经解决的旧错误。"""

        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(report, encoding="utf-8")

class LocalEnvironmentPreflight:
    """检查本地 Linux 环境中的计算软件是否已经正确部署。"""

    def check(self, config: PreflightConfig) -> PreflightResult:
        """检查单个软件；默认不运行正式计算。"""

        spec = KNOWN_SOFTWARE[config.software]
        executable = self._find_executable(config, spec)
        if executable is None:
            candidates = ", ".join(spec.executable_candidates)
            return PreflightResult(
                software=config.software,
                status=PreflightStatus.NOT_FOUND,
                executable=None,
                message=f"未找到可执行程序；已检查：{candidates}",
            )

        # 显式路径可能存在但没有 Linux 执行权限，因此需要单独报告。
        if not executable.is_file() or not os.access(executable, os.X_OK):
            return PreflightResult(
                software=config.software,
                status=PreflightStatus.NOT_EXECUTABLE,
                executable=executable,
                message=f"文件存在，但不可执行：{executable}",
            )

        if not config.check_version:
            return PreflightResult(
                software=config.software,
                status=PreflightStatus.READY,
                executable=executable,
                message="已找到本地可执行程序且权限正常",
            )

        version_args = config.version_args or spec.version_args
        if version_args is None:
            return PreflightResult(
                software=config.software,
                status=PreflightStatus.VERSION_CHECK_FAILED,
                executable=executable,
                message="该软件没有默认的安全版本查询命令，请显式提供 version_args",
            )

        return self._check_version(config, spec, executable, version_args)

    def check_many(self, configs: list[PreflightConfig]) -> list[PreflightResult]:
        """依次检查多个软件，并保持调用者传入的顺序。"""

        return [self.check(config) for config in configs]

    @staticmethod
    def _find_executable(
        config: PreflightConfig, spec: SoftwareSpec
    ) -> Optional[Path]:
        """优先使用显式路径，否则按照候选名称搜索 Linux PATH。"""

        if config.executable is not None:
            # strict=False 允许路径不存在，后续统一返回 NOT_FOUND。
            explicit_path = config.executable.resolve(strict=False)
            return explicit_path if explicit_path.exists() else None

        for candidate in spec.executable_candidates:
            located = shutil.which(candidate)
            if located is not None:
                return Path(located).resolve()
        return None

    @staticmethod
    def _check_version(
        config: PreflightConfig,
        spec: SoftwareSpec,
        executable: Path,
        version_args: tuple[str, ...],
    ) -> PreflightResult:
        """使用参数列表执行受控探测，避免 shell=True 和命令注入。"""

        command = [str(executable), *version_args]
        orca_default_probe = config.software == "orca" and version_args == ("--version",)
        # ORCA 会把 --version 当文件名。临时目录里没有同名用户输入。
        try:
            probe_directory = (
                TemporaryDirectory(prefix="traversal-orca-probe-")
                if orca_default_probe
                else nullcontext()
            )
            with probe_directory as cwd:
                completed = subprocess.run(
                    command,
                    cwd=cwd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    encoding="utf-8",
                    errors="replace",
                    timeout=config.timeout_seconds,
                    check=False,
                )
        except (OSError, subprocess.TimeoutExpired) as error:
            return PreflightResult(
                software=config.software,
                status=PreflightStatus.VERSION_CHECK_FAILED,
                executable=executable,
                message=f"版本探测无法完成：{error}",
            )

        output = completed.stdout.strip()
        matched_version: Optional[str] = None
        if spec.version_pattern is not None:
            match = re.search(spec.version_pattern, output, flags=re.MULTILINE)
            if match is None:
                return PreflightResult(
                    software=config.software,
                    status=PreflightStatus.VERSION_CHECK_FAILED,
                    executable=executable,
                    message="版本探测输出中没有识别到预期的软件版本横幅",
                    version_output=output or None,
                )
            matched_version = match.group(0).strip()

        known_orca_exit = (
            orca_default_probe
            and completed.returncode == 2
            and any(
                line.rstrip().endswith("Cannot open input file: --version")
                for line in output.splitlines()
            )
        )
        if completed.returncode not in spec.accepted_version_return_codes or (
            config.software == "orca" and completed.returncode != 0 and not known_orca_exit
        ):
            return PreflightResult(
                software=config.software,
                status=PreflightStatus.VERSION_CHECK_FAILED,
                executable=executable,
                message=f"版本命令退出码为 {completed.returncode}",
                version_output=output or None,
            )

        return PreflightResult(
            software=config.software,
            status=PreflightStatus.READY,
            executable=executable,
            message=(
                "已识别版本横幅；该软件的版本探测退出码已知且可接受"
                if completed.returncode != 0
                else "可执行程序和版本探测均通过"
            ),
            version_output=matched_version or output or None,
        )
