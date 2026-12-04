"""Safe job preparation and sequential batch orchestration.

This module composes the initial discovery, preflight, and local-execution
modules.  It does not replace their public contracts or scientific logic.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum
from math import isfinite
from pathlib import Path
from typing import Iterable, Optional

from .modules import (
    CleanupPolicy,
    DiscoveryConfig,
    ExecutionRequest,
    FileDiscovery,
    LocalCalculationRunner,
    OutputMarkerValidator,
    PreflightResult,
    ValidationContext,
)
from .modules._paths import same_file


class JobPreparationStatus(str, Enum):
    """How an input reached its dedicated job directory."""

    COPIED = "copied"
    REUSED = "reused"


@dataclass(frozen=True)
class JobPreparationConfig:
    """Configuration for copying discovered inputs into dedicated jobs."""

    input_root: Path
    jobs_root: Path
    extensions: tuple[str, ...] = (".inp",)
    recursive: bool = True
    manifest_file: Optional[Path] = None

    def __post_init__(self) -> None:
        input_root = Path(self.input_root).expanduser().resolve(strict=False)
        jobs_root = Path(self.jobs_root).expanduser().resolve(strict=False)
        manifest_file = Path(self.manifest_file or "batch-manifest.json").expanduser()
        if not manifest_file.is_absolute():
            manifest_file = jobs_root / manifest_file
        manifest_file = _resolve_state_file(manifest_file, "任务清单")

        object.__setattr__(self, "input_root", input_root)
        object.__setattr__(self, "jobs_root", jobs_root)
        object.__setattr__(self, "manifest_file", manifest_file)
        if jobs_root not in manifest_file.parents:
            raise ValueError("任务清单必须位于 jobs 根目录内部")


@dataclass(frozen=True)
class PreparedJob:
    """One immutable source-to-job mapping."""

    task_id: str
    source_file: Path
    source_sha256: str
    work_directory: Path
    input_file: Path
    output_file: Path
    execution_log: Path
    preparation_status: JobPreparationStatus


@dataclass(frozen=True)
class JobPreparationResult:
    """Result of a complete, deterministic preparation pass."""

    input_root: Path
    jobs_root: Path
    manifest_file: Path
    jobs: tuple[PreparedJob, ...]

    @property
    def copied_count(self) -> int:
        return sum(
            job.preparation_status is JobPreparationStatus.COPIED for job in self.jobs
        )

    @property
    def reused_count(self) -> int:
        return sum(
            job.preparation_status is JobPreparationStatus.REUSED for job in self.jobs
        )


class JobPreparer:
    """Create one work directory per input without overwriting user data."""

    def prepare(self, config: JobPreparationConfig) -> JobPreparationResult:
        self._validate_roots(config)
        discovered = FileDiscovery().discover(
            DiscoveryConfig(
                root=config.input_root,
                extensions=config.extensions,
                recursive=config.recursive,
            )
        )
        if not discovered:
            extensions = ", ".join(config.extensions)
            raise ValueError(
                f"输入目录中没有发现匹配文件：{config.input_root} ({extensions})"
            )

        jobs: list[PreparedJob] = []
        for item in discovered:
            relative_without_suffix = item.relative_path.with_suffix("")
            work_directory = config.jobs_root / relative_without_suffix
            resolved_directory = work_directory.resolve(strict=False)
            if config.jobs_root not in resolved_directory.parents:
                raise ValueError(
                    "任务目录通过符号链接越过 jobs 根目录，拒绝写入："
                    f"{resolved_directory}"
                )
            if work_directory != resolved_directory:
                raise ValueError(f"任务目录不能经过符号链接：{work_directory}")

            input_file = work_directory / item.filename
            output_file = work_directory / f"{item.prefix}.out"
            if input_file.name.casefold() == output_file.name.casefold():
                raise ValueError(f"任务输入与默认输出同名：{input_file}")

            source_sha256 = _sha256(item.path)
            reused = self._validate_existing_target(
                item.path, source_sha256, work_directory, input_file
            )
            jobs.append(
                PreparedJob(
                    task_id=relative_without_suffix.as_posix(),
                    source_file=item.path,
                    source_sha256=source_sha256,
                    work_directory=work_directory,
                    input_file=input_file,
                    output_file=output_file,
                    execution_log=work_directory / f"{item.prefix}.execution.log",
                    preparation_status=(
                        JobPreparationStatus.REUSED
                        if reused
                        else JobPreparationStatus.COPIED
                    ),
                )
            )

        task_directories = _validate_task_directories(jobs)
        _require_separate_state_file(config.manifest_file, task_directories, "任务清单")
        config.jobs_root.mkdir(parents=True, exist_ok=True)
        for job in jobs:
            if job.preparation_status is JobPreparationStatus.COPIED:
                job.work_directory.mkdir(parents=True, exist_ok=True)
                self._atomic_copy(job)

        result = JobPreparationResult(
            input_root=config.input_root,
            jobs_root=config.jobs_root,
            manifest_file=config.manifest_file,
            jobs=tuple(jobs),
        )
        self._write_manifest(result)
        return result

    @staticmethod
    def _validate_roots(config: JobPreparationConfig) -> None:
        if not config.input_root.is_dir():
            raise NotADirectoryError(f"输入根目录不存在或不是目录：{config.input_root}")
        if config.input_root == config.jobs_root:
            raise ValueError("输入根目录和 jobs 根目录不能相同")
        if config.input_root in config.jobs_root.parents:
            raise ValueError("jobs 根目录不能位于输入根目录内部，以免重复发现复制文件")
        if config.jobs_root in config.input_root.parents:
            raise ValueError("输入根目录不能位于 jobs 根目录内部")

    @staticmethod
    def _validate_existing_target(
        source_file: Path,
        source_sha256: str,
        work_directory: Path,
        input_file: Path,
    ) -> bool:
        if input_file.is_symlink():
            raise ValueError(f"任务输入目标不能是符号链接：{input_file}")
        if input_file.exists():
            if not input_file.is_file():
                raise ValueError(f"任务输入目标存在但不是普通文件：{input_file}")
            if same_file(input_file, source_file):
                raise ValueError(f"任务输入目标必须独立于源文件：{input_file}")
            if _sha256(input_file) != source_sha256:
                raise ValueError(
                    "任务输入与源文件内容不同，拒绝覆盖："
                    f"{source_file} -> {input_file}"
                )
            return True

        if work_directory.exists():
            if not work_directory.is_dir():
                raise ValueError(f"任务目录目标存在但不是目录：{work_directory}")
            if any(work_directory.iterdir()):
                raise ValueError(
                    f"任务目录已有内容但缺少预期输入，拒绝写入：{work_directory}"
                )
        return False

    @staticmethod
    def _atomic_copy(job: PreparedJob) -> None:
        destination = job.input_file
        temporary_path: Optional[Path] = None
        try:
            with tempfile.NamedTemporaryFile(
                prefix=f".{destination.name}.",
                suffix=".tmp",
                dir=destination.parent,
                delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
            shutil.copy2(job.source_file, temporary_path)
            if _sha256(temporary_path) != job.source_sha256:
                raise ValueError(f"复制期间源输入发生改变：{job.source_file}")
            # 同目录发布完整副本。若目标已创建，link 会报错并保留现有文件。
            os.link(temporary_path, destination)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def _write_manifest(self, result: JobPreparationResult) -> None:
        payload = {
            "schema_version": 1,
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "input_root": str(result.input_root),
            "jobs_root": str(result.jobs_root),
            "job_count": len(result.jobs),
            "copied_count": result.copied_count,
            "reused_count": result.reused_count,
            "jobs": [self._job_payload(job) for job in result.jobs],
        }
        _atomic_write_json(result.manifest_file, payload)

    @staticmethod
    def _job_payload(job: PreparedJob) -> dict[str, object]:
        return {
            "task_id": job.task_id,
            "source_file": str(job.source_file),
            "source_sha256": job.source_sha256,
            "work_directory": str(job.work_directory),
            "input_file": str(job.input_file),
            "output_file": str(job.output_file),
            "execution_log": str(job.execution_log),
            "preparation_status": job.preparation_status.value,
        }


class BatchTaskStatus(str, Enum):
    """Persistent state of one sequential batch task."""

    PENDING = "pending"
    SUCCESS = "success"
    SKIPPED_SUCCESS = "skipped_success"
    BLOCKED_EXISTING_OUTPUT = "blocked_existing_output"
    FAILED = "failed"


@dataclass(frozen=True)
class BatchExecutionConfig:
    """Runtime settings shared by every prepared job in one batch."""

    software: str
    summary_file: Path
    argument_template: tuple[str, ...]
    required_markers: tuple[str, ...]
    failure_markers: tuple[str, ...] = ()
    timeout_seconds: Optional[float] = None
    cleanup_policy: CleanupPolicy = CleanupPolicy.QUARANTINE
    rerun_failed: bool = False
    stop_on_failure: bool = False

    def __post_init__(self) -> None:
        summary_file = _resolve_state_file(Path(self.summary_file).expanduser(), "批次摘要")
        object.__setattr__(self, "summary_file", summary_file)
        if not self.argument_template:
            raise ValueError("批次执行参数模板不能为空")
        if not self.required_markers or any(
            not marker.strip() for marker in self.required_markers
        ):
            raise ValueError("批次执行至少需要一个成功标志，且标志不能为空")
        if any(not marker.strip() for marker in self.failure_markers):
            raise ValueError("失败标志不能为空")
        if self.timeout_seconds is not None and (
            not isfinite(self.timeout_seconds) or self.timeout_seconds <= 0
        ):
            raise ValueError("运行超时时间必须为大于 0 的有限值")

    def validate_summary_location(self, jobs_root: Path, manifest_file: Path) -> None:
        """Check static summary constraints before preparing directories."""

        if jobs_root not in self.summary_file.parents:
            raise ValueError("批次摘要必须位于 jobs 根目录内部")
        if same_file(self.summary_file, manifest_file):
            raise ValueError("批次摘要不能与任务清单使用同一路径")
        if (
            self.summary_file in manifest_file.parents
            or manifest_file in self.summary_file.parents
        ):
            raise ValueError("批次摘要与任务清单不能互为父路径")


@dataclass(frozen=True)
class BatchTaskResult:
    """Serializable outcome of one task."""

    task_id: str
    status: BatchTaskStatus
    message: str
    work_directory: Path
    input_file: Path
    output_file: Path
    execution_log: Path
    return_code: Optional[int]
    duration_seconds: float


@dataclass(frozen=True)
class BatchExecutionResult:
    """Final result of one sequential run."""

    software: str
    summary_file: Path
    tasks: tuple[BatchTaskResult, ...]

    @property
    def successful(self) -> bool:
        return all(
            task.status in (BatchTaskStatus.SUCCESS, BatchTaskStatus.SKIPPED_SUCCESS)
            for task in self.tasks
        )


class SequentialBatchRunner:
    """Run prepared jobs one at a time and persist state after every task."""

    def run(
        self,
        preflight: PreflightResult,
        preparation: JobPreparationResult,
        config: BatchExecutionConfig,
    ) -> BatchExecutionResult:
        if not preflight.ready or preflight.executable is None:
            raise ValueError(f"批次执行被环境预检拒绝：{preflight.message}")
        if preflight.software != config.software:
            raise ValueError(
                f"预检软件 {preflight.software} 与批次软件 {config.software} 不一致"
            )
        if not preparation.jobs:
            raise ValueError("批次必须包含至少一个任务")
        config.validate_summary_location(preparation.jobs_root, preparation.manifest_file)
        task_directories = _validate_task_directories(preparation.jobs)
        _require_separate_state_file(config.summary_file, task_directories, "批次摘要")
        requests = [
            self._build_request(job, preparation.jobs_root, config)
            for job in preparation.jobs
        ]
        started_at = datetime.now().astimezone()
        results: list[BatchTaskResult] = [
            self._pending_result(job) for job in preparation.jobs
        ]
        self._write_summary(config, preparation, started_at, results)

        runner = LocalCalculationRunner()
        validator = OutputMarkerValidator(
            required_markers=config.required_markers,
            failure_markers=config.failure_markers,
        )
        for index, (job, request) in enumerate(zip(preparation.jobs, requests)):
            existing = self._classify_existing_output(job, config.software, validator)
            if existing is BatchTaskStatus.SKIPPED_SUCCESS:
                result = replace(
                    results[index],
                    status=existing,
                    message="已有输出和执行日志验证通过，安全跳过",
                )
            elif (
                existing is BatchTaskStatus.BLOCKED_EXISTING_OUTPUT
                and not config.rerun_failed
            ):
                result = replace(
                    results[index],
                    status=existing,
                    message="已有输出或执行日志未通过验证。可使用 --rerun-failed 归档后重跑",
                )
            else:
                if existing is BatchTaskStatus.BLOCKED_EXISTING_OUTPUT:
                    self._archive_previous_artifacts(job)
                execution = runner.run(preflight, request, validator)
                result = replace(
                    results[index],
                    status=(
                        BatchTaskStatus.SUCCESS
                        if execution.successful
                        else BatchTaskStatus.FAILED
                    ),
                    message=execution.message,
                    return_code=execution.return_code,
                    duration_seconds=execution.duration_seconds,
                )
            results[index] = result
            self._write_summary(config, preparation, started_at, results)
            if config.stop_on_failure and result.status in (
                BatchTaskStatus.FAILED,
                BatchTaskStatus.BLOCKED_EXISTING_OUTPUT,
            ):
                break

        return BatchExecutionResult(
            software=config.software,
            summary_file=config.summary_file,
            tasks=tuple(results),
        )

    @classmethod
    def _build_request(
        cls, job: PreparedJob, jobs_root: Path, config: BatchExecutionConfig
    ) -> ExecutionRequest:
        directory = job.work_directory
        if jobs_root not in directory.parents or directory.resolve() != directory:
            raise ValueError(f"任务目录不在 jobs 根目录内或经过符号链接：{directory}")
        for path in (job.input_file, job.output_file, job.execution_log):
            if path.parent != directory or path.is_symlink():
                raise ValueError(f"任务文件必须直接位于任务目录内且不能是符号链接：{path}")
            if path.exists() and not path.is_file():
                raise ValueError(f"任务文件路径已被非普通文件占用：{path}")
        if same_file(job.input_file, job.output_file):
            raise ValueError(f"任务输入与输出不能是同一个文件：{job.input_file}")
        if not job.input_file.is_file() or _sha256(job.input_file) != job.source_sha256:
            raise ValueError(f"任务输入缺失或已偏离准备清单：{job.input_file}")
        return ExecutionRequest(
            arguments=cls._render_arguments(config.argument_template, job),
            work_directory=directory,
            input_file=job.input_file,
            output_file=job.output_file,
            log_file=job.execution_log,
            timeout_seconds=config.timeout_seconds,
            cleanup_policy=config.cleanup_policy,
        )

    @staticmethod
    def _render_arguments(
        template: tuple[str, ...], job: PreparedJob
    ) -> tuple[str, ...]:
        values = {
            "input_name": job.input_file.name,
            "input_path": str(job.input_file),
            "task_id": job.task_id,
            "work_directory": str(job.work_directory),
        }
        rendered: list[str] = []
        for argument in template:
            try:
                rendered.append(argument.format_map(values))
            except KeyError as error:
                supported = ", ".join(sorted(values))
                raise ValueError(
                    f"未知批次参数占位符：{error.args[0]}；支持：{supported}"
                ) from error
            except (ValueError, AttributeError, IndexError) as error:
                raise ValueError(f"无效批次参数模板 {argument!r}：{error}") from error
        return tuple(rendered)

    @staticmethod
    def _pending_result(job: PreparedJob) -> BatchTaskResult:
        return BatchTaskResult(
            task_id=job.task_id,
            status=BatchTaskStatus.PENDING,
            message="等待执行",
            work_directory=job.work_directory,
            input_file=job.input_file,
            output_file=job.output_file,
            execution_log=job.execution_log,
            return_code=None,
            duration_seconds=0.0,
        )

    @staticmethod
    def _classify_existing_output(
        job: PreparedJob, software: str, validator: OutputMarkerValidator
    ) -> Optional[BatchTaskStatus]:
        if not job.output_file.exists() and not job.execution_log.exists():
            return None
        if not job.output_file.is_file() or not _recorded_success(job.execution_log, software):
            return BatchTaskStatus.BLOCKED_EXISTING_OUTPUT
        validation = validator.validate(
            ValidationContext(
                software=software,
                work_directory=job.work_directory,
                input_file=job.input_file,
                output_file=job.output_file,
                return_code=0,
            )
        )
        return (
            BatchTaskStatus.SKIPPED_SUCCESS
            if validation.success
            else BatchTaskStatus.BLOCKED_EXISTING_OUTPUT
        )

    @staticmethod
    def _archive_previous_artifacts(job: PreparedJob) -> None:
        archive_root = job.work_directory / ".previous"
        if archive_root.is_symlink():
            raise ValueError(f"失败归档目录不能是符号链接：{archive_root}")
        timestamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S%z")
        archive = archive_root / timestamp
        counter = 1
        while archive.exists() or archive.is_symlink():
            archive = archive_root / f"{timestamp}.{counter}"
            counter += 1

        candidates = [
            path
            for path in job.work_directory.iterdir()
            if path != job.input_file and path != archive_root
        ]
        if not candidates:
            return
        archive.mkdir(parents=True, exist_ok=False)
        for path in candidates:
            shutil.move(str(path), str(archive / path.name))

    def _write_summary(
        self,
        config: BatchExecutionConfig,
        preparation: JobPreparationResult,
        started_at: datetime,
        results: list[BatchTaskResult],
    ) -> None:
        counts = {status.value: 0 for status in BatchTaskStatus}
        for result in results:
            counts[result.status.value] += 1
        payload = {
            "schema_version": 1,
            "software": config.software,
            "started_at": started_at.isoformat(timespec="seconds"),
            "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "input_root": str(preparation.input_root),
            "jobs_root": str(preparation.jobs_root),
            "manifest_file": str(preparation.manifest_file),
            "summary_file": str(config.summary_file),
            "counts": counts,
            "tasks": [self._task_payload(result) for result in results],
        }
        _atomic_write_json(config.summary_file, payload)

    @staticmethod
    def _task_payload(result: BatchTaskResult) -> dict[str, object]:
        return {
            "task_id": result.task_id,
            "status": result.status.value,
            "message": result.message,
            "work_directory": str(result.work_directory),
            "input_file": str(result.input_file),
            "output_file": str(result.output_file),
            "execution_log": str(result.execution_log),
            "return_code": result.return_code,
            "duration_seconds": round(result.duration_seconds, 6),
        }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _resolve_state_file(path: Path, label: str) -> Path:
    if path.is_symlink():
        raise ValueError(f"{label}不能是符号链接：{path}")
    resolved = path.resolve(strict=False)
    if resolved.exists() and not resolved.is_file():
        raise ValueError(f"{label}目标不是普通文件：{resolved}")
    for parent in resolved.parents:
        if parent.exists() and not parent.is_dir():
            raise ValueError(f"{label}的上级路径不是目录：{parent}")
    return resolved


def _validate_task_directories(jobs: Iterable[PreparedJob]) -> set[Path]:
    directories: set[Path] = set()
    for job in jobs:
        if job.work_directory in directories:
            raise ValueError(f"多个输入文件映射到同一任务目录：{job.work_directory}")
        directories.add(job.work_directory)
    for directory in sorted(directories):
        for parent in directory.parents:
            if parent in directories:
                raise ValueError(f"任务目录不能互相嵌套：{parent} 与 {directory}")
    return directories


def _require_separate_state_file(path: Path, directories: set[Path], label: str) -> None:
    for directory in directories:
        if path == directory or path in directory.parents or directory in path.parents:
            raise ValueError(f"{label}路径与任务目录冲突：{path}")


def _recorded_success(path: Path, software: str) -> bool:
    """Recognize the execution log emitted by the single-job runner."""

    try:
        with path.open(encoding="utf-8") as log:
            if (
                log.readline().rstrip("\n") != "本地计算执行报告"
                or log.readline().rstrip("\n") != f"软件：{software}"
                or log.readline().rstrip("\n") != "状态：success"
            ):
                return False
            return any(line.rstrip("\n") == "退出码：0" for line in log)
    except (OSError, UnicodeError):
        return False


def _atomic_write_json(path: Path, payload: dict[str, object]) -> None:
    """Replace a JSON state file atomically in its destination directory."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=f".{path.name}.",
            suffix=".tmp",
            dir=path.parent,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            json.dump(payload, temporary, ensure_ascii=False, indent=2)
            temporary.write("\n")
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


__all__ = [
    "BatchExecutionConfig",
    "BatchExecutionResult",
    "BatchTaskResult",
    "BatchTaskStatus",
    "JobPreparationConfig",
    "JobPreparationResult",
    "JobPreparationStatus",
    "JobPreparer",
    "PreparedJob",
    "SequentialBatchRunner",
]
