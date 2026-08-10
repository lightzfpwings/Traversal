"""把发现的输入文件转换成稳定任务计划。"""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from chem_traversal.contracts import TaskSpec, WorkflowPlan
from chem_traversal.modules import DiscoveredFile


class SimpleTaskPlanner:
    """雏形规划器：一个输入文件对应一个本地计算任务。"""

    _PLACEHOLDERS = (
        "input_name",
        "input_path",
        "prefix",
        "workdir",
        "relative_path",
    )

    def build(
        self,
        files: list[DiscoveredFile],
        software: str,
        root: Path,
        argument_templates: tuple[str, ...] = ("{input_name}",),
        output_suffix: str = ".out",
        log_suffix: str = ".execution.log",
    ) -> WorkflowPlan:
        """生成顺序稳定的计划，不启动任何外部软件。"""

        normalized_software = software.strip().lower()
        if not normalized_software:
            raise ValueError("规划软件名称不能为空")
        self._validate_artifact_suffix(output_suffix, "输出文件后缀")
        self._validate_artifact_suffix(log_suffix, "日志文件后缀")
        if output_suffix == log_suffix:
            raise ValueError("输出文件后缀和日志文件后缀不能相同")

        tasks = tuple(
            self._build_task(
                item,
                normalized_software,
                argument_templates,
                output_suffix,
                log_suffix,
            )
            for item in files
        )
        self._validate_artifact_paths(tasks)
        return WorkflowPlan(
            plan_id=uuid4().hex,
            software=normalized_software,
            root=Path(root).expanduser().resolve(strict=False),
            created_at=self._created_at(),
            tasks=tasks,
        )

    def _build_task(
        self,
        item: DiscoveredFile,
        software: str,
        argument_templates: tuple[str, ...],
        output_suffix: str,
        log_suffix: str,
    ) -> TaskSpec:
        values = {
            "input_name": item.filename,
            "input_path": str(item.path),
            "prefix": item.prefix,
            "workdir": str(item.directory),
            "relative_path": str(item.relative_path),
        }
        arguments = tuple(
            self._expand_template(template, values) for template in argument_templates
        )
        identity = f"{software}\0{item.relative_path}".encode("utf-8")
        task_id = sha256(identity).hexdigest()[:16]
        return TaskSpec(
            task_id=task_id,
            software=software,
            input_file=item.path,
            relative_input=item.relative_path,
            work_directory=item.directory,
            output_file=item.directory / f"{item.prefix}{output_suffix}",
            log_file=item.directory / f"{item.prefix}{log_suffix}",
            arguments=arguments,
        )

    @staticmethod
    def _validate_artifact_suffix(value: str, label: str) -> None:
        """后缀只能改变文件名，不能创建目录或逃逸工作目录。"""

        if not value:
            raise ValueError(f"{label}不能为空")
        if "\x00" in value:
            raise ValueError(f"{label}不能包含空字符")
        if "/" in value or "\\" in value:
            raise ValueError(f"{label}不能包含路径分隔符：{value}")

    @staticmethod
    def _validate_artifact_paths(tasks: tuple[TaskSpec, ...]) -> None:
        """拒绝任务 ID、输入、输出或日志之间的路径碰撞。"""

        task_ids: set[str] = set()
        owners: dict[Path, str] = {}
        for task in tasks:
            if task.task_id in task_ids:
                raise ValueError(f"任务计划包含重复任务 ID：{task.task_id}")
            task_ids.add(task.task_id)

            entries = (
                (task.input_file, f"任务 {task.task_id} 的输入"),
                (task.output_file, f"任务 {task.task_id} 的输出"),
                (task.log_file, f"任务 {task.task_id} 的日志"),
            )
            for path, owner in entries:
                previous = owners.get(path)
                if previous is not None:
                    raise ValueError(
                        f"任务产物路径冲突：{previous} 与 {owner} 均使用 {path}"
                    )
                owners[path] = owner

    def _expand_template(self, template: str, values: dict[str, str]) -> str:
        result = template
        for name in self._PLACEHOLDERS:
            result = result.replace("{" + name + "}", values[name])
        if "{" in result or "}" in result:
            allowed = ", ".join("{" + name + "}" for name in self._PLACEHOLDERS)
            raise ValueError(f"命令参数包含未知占位符：{template}；允许：{allowed}")
        if "\x00" in result:
            raise ValueError("命令参数不能包含空字符")
        return result

    @staticmethod
    def _created_at() -> str:
        from datetime import datetime

        return datetime.now().astimezone().isoformat(timespec="seconds")


__all__ = ["SimpleTaskPlanner"]
