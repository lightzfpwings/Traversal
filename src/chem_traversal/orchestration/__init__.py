"""可运行的顺序工作流雏形。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from chem_traversal.contracts import (
    TaskResult,
    TaskStatus,
    WorkflowSnapshot,
    WorkflowStatus,
)
from chem_traversal.modules import (
    CleanupPolicy,
    DiscoveryConfig,
    ExecutionRequest,
    ExitCodeValidator,
    FileDiscovery,
    LocalCalculationRunner,
    LocalEnvironmentPreflight,
    OutputMarkerValidator,
    PreflightConfig,
)
from chem_traversal.persistence import JsonStateStore
from chem_traversal.planning import SimpleTaskPlanner


@dataclass(frozen=True)
class PrototypeWorkflowConfig:
    """0.2.0a2.dev1 雏形支持的最小配置。"""

    root: Path
    extensions: tuple[str, ...]
    software: str
    executable: Optional[Path] = None
    state_file: Optional[Path] = None
    recursive: bool = True
    leaf_directories_only: bool = False
    include_hidden: bool = False
    execute: bool = False
    argument_templates: tuple[str, ...] = ("{input_name}",)
    output_suffix: str = ".out"
    log_suffix: str = ".execution.log"
    success_markers: tuple[str, ...] = ()
    failure_markers: tuple[str, ...] = ()
    allow_exit_code_only: bool = False
    timeout_seconds: Optional[float] = None
    cleanup_policy: CleanupPolicy = CleanupPolicy.QUARANTINE
    overwrite_output: bool = False
    overwrite_log: bool = False
    stop_on_failure: bool = False

    def __post_init__(self) -> None:
        root = Path(self.root).expanduser().resolve(strict=False)
        state_file = Path(self.state_file or root / ".traversal" / "prototype-state.json")
        if not state_file.is_absolute():
            state_file = root / state_file
        object.__setattr__(self, "root", root)
        object.__setattr__(self, "state_file", state_file.resolve(strict=False))
        if self.executable is not None:
            object.__setattr__(
                self,
                "executable",
                Path(self.executable).expanduser().resolve(strict=False),
            )
        if state_file.exists() and state_file.is_dir():
            raise ValueError(f"状态文件路径不能是目录：{state_file}")
        if self.execute and not self.success_markers and not self.allow_exit_code_only:
            raise ValueError(
                "真实执行必须提供 success_markers；如果明确接受仅按退出码判断，"
                "请设置 allow_exit_code_only=True"
            )
        if self.timeout_seconds is not None and self.timeout_seconds <= 0:
            raise ValueError("任务超时时间必须大于 0")


@dataclass(frozen=True)
class PrototypeWorkflowResult:
    """雏形工作流对 CLI 和未来 API 返回的结果。"""

    snapshot: WorkflowSnapshot
    state_file: Path

    @property
    def successful(self) -> bool:
        return self.snapshot.status in (
            WorkflowStatus.PLANNED,
            WorkflowStatus.COMPLETED,
        )


class PrototypeWorkflow:
    """发现、规划、预检并可选顺序执行任务。"""

    def run(self, config: PrototypeWorkflowConfig) -> PrototypeWorkflowResult:
        discovery = FileDiscovery().discover(
            DiscoveryConfig(
                root=config.root,
                extensions=config.extensions,
                recursive=config.recursive,
                leaf_directories_only=config.leaf_directories_only,
                include_hidden=config.include_hidden,
            )
        )
        plan = SimpleTaskPlanner().build(
            discovery,
            software=config.software,
            root=config.root,
            argument_templates=config.argument_templates,
            output_suffix=config.output_suffix,
            log_suffix=config.log_suffix,
        )
        self._validate_state_path(plan, config)
        store = JsonStateStore(config.state_file)
        task_results = {
            task.task_id: TaskResult(
                task_id=task.task_id,
                status=TaskStatus.PLANNED,
                message="任务已规划，尚未执行",
            )
            for task in plan.tasks
        }

        if not plan.tasks:
            snapshot = WorkflowSnapshot.create(
                plan,
                WorkflowStatus.COMPLETED,
                (),
                "没有发现匹配的输入文件",
            )
            store.save(snapshot)
            return PrototypeWorkflowResult(snapshot, config.state_file)

        initial = self._snapshot(
            plan,
            WorkflowStatus.PLANNED,
            task_results,
            f"已规划 {len(plan.tasks)} 个任务",
        )
        store.save(initial)

        preflight = LocalEnvironmentPreflight().check(
            PreflightConfig(software=config.software, executable=config.executable)
        )
        if not preflight.ready:
            for task in plan.tasks:
                task_results[task.task_id] = TaskResult(
                    task_id=task.task_id,
                    status=TaskStatus.PREFLIGHT_FAILED,
                    message=preflight.message,
                )
            snapshot = self._snapshot(
                plan,
                WorkflowStatus.PREFLIGHT_FAILED,
                task_results,
                f"软件预检失败：{preflight.message}",
            )
            store.save(snapshot)
            return PrototypeWorkflowResult(snapshot, config.state_file)

        if not config.execute:
            snapshot = self._snapshot(
                plan,
                WorkflowStatus.PLANNED,
                task_results,
                f"演练完成：{len(plan.tasks)} 个任务已规划，软件预检通过",
            )
            store.save(snapshot)
            return PrototypeWorkflowResult(snapshot, config.state_file)

        validator = (
            OutputMarkerValidator(
                required_markers=config.success_markers,
                failure_markers=config.failure_markers,
            )
            if config.success_markers or config.failure_markers
            else ExitCodeValidator()
        )
        runner = LocalCalculationRunner()
        stopped = False
        for task in plan.tasks:
            if stopped:
                task_results[task.task_id] = TaskResult(
                    task_id=task.task_id,
                    status=TaskStatus.SKIPPED,
                    message="前序任务失败，按 stop_on_failure 策略跳过",
                )
                store.save(
                    self._snapshot(
                        plan,
                        WorkflowStatus.RUNNING,
                        task_results,
                        f"已跳过任务 {task.task_id}",
                    )
                )
                continue

            task_results[task.task_id] = TaskResult(
                task_id=task.task_id,
                status=TaskStatus.RUNNING,
                message="任务正在执行",
            )
            store.save(
                self._snapshot(
                    plan,
                    WorkflowStatus.RUNNING,
                    task_results,
                    f"正在执行任务 {task.task_id}",
                )
            )
            execution = runner.run(
                preflight,
                ExecutionRequest(
                    arguments=task.arguments,
                    work_directory=task.work_directory,
                    input_file=task.input_file,
                    output_file=task.output_file,
                    log_file=task.log_file,
                    timeout_seconds=config.timeout_seconds,
                    cleanup_policy=config.cleanup_policy,
                    overwrite_output=config.overwrite_output,
                    overwrite_log=config.overwrite_log,
                ),
                validator,
            )
            task_results[task.task_id] = TaskResult(
                task_id=task.task_id,
                status=(TaskStatus.SUCCESS if execution.successful else TaskStatus.FAILED),
                message=execution.message,
                return_code=execution.return_code,
                duration_seconds=execution.duration_seconds,
                affected_files=execution.affected_files,
            )
            store.save(
                self._snapshot(
                    plan,
                    WorkflowStatus.RUNNING,
                    task_results,
                    f"任务 {task.task_id} 已结束：{execution.status.value}",
                )
            )
            if not execution.successful and config.stop_on_failure:
                stopped = True

        final_status, message = self._summarize(task_results)
        snapshot = self._snapshot(plan, final_status, task_results, message)
        store.save(snapshot)
        return PrototypeWorkflowResult(snapshot, config.state_file)

    @staticmethod
    def _snapshot(plan, status, task_results, message) -> WorkflowSnapshot:
        ordered = tuple(task_results[task.task_id] for task in plan.tasks)
        return WorkflowSnapshot.create(plan, status, ordered, message)

    @staticmethod
    def _validate_state_path(plan, config: PrototypeWorkflowConfig) -> None:
        state_file = config.state_file
        assert state_file is not None
        reserved: dict[Path, str] = {}
        if config.executable is not None:
            reserved[config.executable] = "专业软件可执行文件"
        for task in plan.tasks:
            reserved[task.input_file] = f"任务 {task.task_id} 的输入"
            reserved[task.output_file] = f"任务 {task.task_id} 的输出"
            reserved[task.log_file] = f"任务 {task.task_id} 的日志"
        owner = reserved.get(state_file)
        if owner is not None:
            raise ValueError(f"状态文件不能与{owner}使用同一路径：{state_file}")

    @staticmethod
    def _summarize(
        task_results: dict[str, TaskResult]
    ) -> tuple[WorkflowStatus, str]:
        results = tuple(task_results.values())
        success_count = sum(result.status is TaskStatus.SUCCESS for result in results)
        failed_count = sum(result.status is TaskStatus.FAILED for result in results)
        skipped_count = sum(result.status is TaskStatus.SKIPPED for result in results)
        if failed_count == 0 and skipped_count == 0:
            return WorkflowStatus.COMPLETED, f"全部 {success_count} 个任务执行成功"
        if success_count:
            return (
                WorkflowStatus.PARTIAL_FAILURE,
                f"成功 {success_count}，失败 {failed_count}，跳过 {skipped_count}",
            )
        return (
            WorkflowStatus.FAILED,
            f"成功 0，失败 {failed_count}，跳过 {skipped_count}",
        )


__all__ = [
    "PrototypeWorkflow",
    "PrototypeWorkflowConfig",
    "PrototypeWorkflowResult",
]
