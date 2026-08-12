"""雏形使用的原子 JSON 状态存储。"""

from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from chem_traversal.contracts import WorkflowSnapshot
from chem_traversal.version import STATE_SCHEMA_VERSION


class JsonStateStore:
    """保存人可读状态；后续版本可用 SQLite 实现同类接口。"""

    def __init__(self, path: Path) -> None:
        self.path = Path(path).expanduser().resolve(strict=False)

    def save(self, snapshot: WorkflowSnapshot) -> None:
        """先写同目录临时文件，再原子替换正式状态文件。"""

        if self.path.exists():
            if not self.path.is_file():
                raise ValueError(f"状态路径不是普通文件：{self.path}")
            self.load_payload()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = self._to_payload(snapshot)
        encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        temporary_path: Path
        try:
            with NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            ) as handle:
                temporary_path = Path(handle.name)
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, self.path)
        except Exception:
            if "temporary_path" in locals():
                temporary_path.unlink(missing_ok=True)
            raise

    def load_payload(self) -> dict[str, Any]:
        """读取并验证当前 Schema，拒绝把任意文件当作状态文件覆盖。"""

        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(
                f"无法读取 Traversal 状态文件：{self.path}：{error}"
            ) from error
        if not isinstance(payload, dict):
            raise ValueError(f"Traversal 状态文件顶层必须是 JSON 对象：{self.path}")
        schema_version = payload.get("schema_version")
        if schema_version != STATE_SCHEMA_VERSION:
            raise ValueError(
                "Traversal 状态 Schema 不兼容："
                f"期望 {STATE_SCHEMA_VERSION}，实际 {schema_version!r}"
            )
        return payload

    @staticmethod
    def _to_payload(snapshot: WorkflowSnapshot) -> dict[str, Any]:
        plan = snapshot.plan
        results = {result.task_id: result for result in snapshot.task_results}
        tasks = []
        for task in plan.tasks:
            result = results[task.task_id]
            tasks.append(
                {
                    "task_id": task.task_id,
                    "software": task.software,
                    "status": result.status.value,
                    "message": result.message,
                    "input_file": str(task.input_file),
                    "relative_input": str(task.relative_input),
                    "work_directory": str(task.work_directory),
                    "output_file": str(task.output_file),
                    "log_file": str(task.log_file),
                    "arguments": list(task.arguments),
                    "return_code": result.return_code,
                    "duration_seconds": round(result.duration_seconds, 6),
                    "affected_files": [str(path) for path in result.affected_files],
                }
            )
        counts: dict[str, int] = {}
        for result in snapshot.task_results:
            counts[result.status.value] = counts.get(result.status.value, 0) + 1
        return {
            "schema_version": plan.schema_version,
            "package_version": plan.package_version,
            "plan_id": plan.plan_id,
            "workflow_status": snapshot.status.value,
            "message": snapshot.message,
            "software": plan.software,
            "root": str(plan.root),
            "created_at": plan.created_at,
            "updated_at": snapshot.updated_at,
            "summary": counts,
            "tasks": tasks,
        }


__all__ = ["JsonStateStore"]
