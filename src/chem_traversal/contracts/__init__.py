"""新架构雏形使用的稳定数据契约。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional

from chem_traversal.version import STATE_SCHEMA_VERSION, __version__


class TaskStatus(str, Enum):
    """雏形任务的最小状态集合。"""

    PLANNED = "planned"
    PREFLIGHT_FAILED = "preflight_failed"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


class WorkflowStatus(str, Enum):
    """一次雏形工作流的汇总状态。"""

    PLANNED = "planned"
    PREFLIGHT_FAILED = "preflight_failed"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL_FAILURE = "partial_failure"
    FAILED = "failed"


@dataclass(frozen=True)
class TaskSpec:
    """规划器生成、执行器消费的单任务契约。"""

    task_id: str
    software: str
    input_file: Path
    relative_input: Path
    work_directory: Path
    output_file: Path
    log_file: Path
    arguments: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.task_id.strip():
            raise ValueError("任务 ID 不能为空")
        if not self.software.strip():
            raise ValueError("任务软件名称不能为空")
        object.__setattr__(
            self, "input_file", Path(self.input_file).expanduser().resolve(strict=False)
        )
        object.__setattr__(self, "relative_input", Path(self.relative_input))
        object.__setattr__(
            self,
            "work_directory",
            Path(self.work_directory).expanduser().resolve(strict=False),
        )
        object.__setattr__(
            self, "output_file", Path(self.output_file).expanduser().resolve(strict=False)
        )
        object.__setattr__(
            self, "log_file", Path(self.log_file).expanduser().resolve(strict=False)
        )


@dataclass(frozen=True)
class TaskResult:
    """任务当前状态；每次变化都会写入状态快照。"""

    task_id: str
    status: TaskStatus
    message: str
    return_code: Optional[int] = None
    duration_seconds: float = 0.0
    affected_files: tuple[Path, ...] = ()


@dataclass(frozen=True)
class WorkflowPlan:
    """一次批次的不可变执行计划。"""

    plan_id: str
    software: str
    root: Path
    created_at: str
    tasks: tuple[TaskSpec, ...]
    package_version: str = __version__
    schema_version: str = STATE_SCHEMA_VERSION


@dataclass(frozen=True)
class WorkflowSnapshot:
    """可持久化的工作流状态快照。"""

    plan: WorkflowPlan
    status: WorkflowStatus
    task_results: tuple[TaskResult, ...]
    message: str
    updated_at: str

    @classmethod
    def create(
        cls,
        plan: WorkflowPlan,
        status: WorkflowStatus,
        task_results: tuple[TaskResult, ...],
        message: str,
    ) -> "WorkflowSnapshot":
        return cls(
            plan=plan,
            status=status,
            task_results=task_results,
            message=message,
            updated_at=datetime.now().astimezone().isoformat(timespec="seconds"),
        )


__all__ = [
    "TaskResult",
    "TaskSpec",
    "TaskStatus",
    "WorkflowPlan",
    "WorkflowSnapshot",
    "WorkflowStatus",
]
