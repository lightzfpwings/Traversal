import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from chem_traversal import ARCHITECTURE_VERSION, STATE_SCHEMA_VERSION, __version__
from chem_traversal.contracts import TaskStatus, WorkflowStatus
from chem_traversal.orchestration import PrototypeWorkflow, PrototypeWorkflowConfig
from chem_traversal.persistence import JsonStateStore


class PrototypeWorkflowTest(unittest.TestCase):
    """覆盖 0.2.0a2.dev0 的发现、规划、预检、执行和状态持久化链路。"""

    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.input_file = self.root / "water.inp"
        self.input_file.write_text("! HF STO-3G\n* xyz 0 1\n*\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def _program(self, body: str) -> Path:
        program = self.root / "fake_orca"
        program.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        program.chmod(0o755)
        return program

    def test_dry_run_plans_task_and_persists_versioned_state(self) -> None:
        program = self._program("exit 0")
        state_file = self.root / "state" / "prototype.json"

        result = PrototypeWorkflow().run(
            PrototypeWorkflowConfig(
                root=self.root,
                extensions=(".inp",),
                software="orca",
                executable=program,
                state_file=state_file,
            )
        )

        self.assertTrue(result.successful)
        self.assertEqual(result.snapshot.status, WorkflowStatus.PLANNED)
        self.assertEqual(len(result.snapshot.plan.tasks), 1)
        task = result.snapshot.plan.tasks[0]
        self.assertEqual(task.arguments, ("water.inp",))
        self.assertEqual(task.output_file, (self.root / "water.out").resolve())
        self.assertFalse(task.output_file.exists())

        payload = json.loads(state_file.read_text(encoding="utf-8"))
        self.assertEqual(payload["package_version"], __version__)
        self.assertEqual(payload["schema_version"], STATE_SCHEMA_VERSION)
        self.assertEqual(payload["workflow_status"], "planned")
        self.assertEqual(payload["tasks"][0]["status"], "planned")

    def test_execute_runs_cross_module_chain_and_validates_marker(self) -> None:
        program = self._program(
            "echo input=$1\n"
            "echo 'ORCA TERMINATED NORMALLY'\n"
        )
        state_file = self.root / "prototype.json"

        result = PrototypeWorkflow().run(
            PrototypeWorkflowConfig(
                root=self.root,
                extensions=(".inp",),
                software="orca",
                executable=program,
                state_file=state_file,
                execute=True,
                success_markers=("ORCA TERMINATED NORMALLY",),
            )
        )

        self.assertEqual(result.snapshot.status, WorkflowStatus.COMPLETED)
        self.assertEqual(result.snapshot.task_results[0].status, TaskStatus.SUCCESS)
        output = self.root / "water.out"
        self.assertIn("input=water.inp", output.read_text(encoding="utf-8"))
        payload = json.loads(state_file.read_text(encoding="utf-8"))
        self.assertEqual(payload["summary"], {"success": 1})

    def test_preflight_failure_is_persisted_without_starting_task(self) -> None:
        state_file = self.root / "prototype.json"

        result = PrototypeWorkflow().run(
            PrototypeWorkflowConfig(
                root=self.root,
                extensions=(".inp",),
                software="orca",
                executable=self.root / "missing-orca",
                state_file=state_file,
            )
        )

        self.assertEqual(result.snapshot.status, WorkflowStatus.PREFLIGHT_FAILED)
        self.assertEqual(
            result.snapshot.task_results[0].status, TaskStatus.PREFLIGHT_FAILED
        )
        payload = json.loads(state_file.read_text(encoding="utf-8"))
        self.assertEqual(payload["workflow_status"], "preflight_failed")
        self.assertFalse((self.root / "water.out").exists())

    def test_execute_requires_marker_or_explicit_exit_code_permission(self) -> None:
        with self.assertRaisesRegex(ValueError, "真实执行必须提供"):
            PrototypeWorkflowConfig(
                root=self.root,
                extensions=(".inp",),
                software="orca",
                executable=self.root / "fake_orca",
                execute=True,
            )

    def test_version_constants_describe_alpha_prototype(self) -> None:
        self.assertEqual(__version__, "0.2.0a2.dev0")
        self.assertEqual(ARCHITECTURE_VERSION, "prototype-1")
        self.assertEqual(STATE_SCHEMA_VERSION, "prototype-state-1")

    def test_state_file_cannot_overwrite_input(self) -> None:
        original = self.input_file.read_text(encoding="utf-8")
        program = self._program("exit 0")

        with self.assertRaisesRegex(ValueError, "状态文件不能与"):
            PrototypeWorkflow().run(
                PrototypeWorkflowConfig(
                    root=self.root,
                    extensions=(".inp",),
                    software="orca",
                    executable=program,
                    state_file=self.input_file,
                )
            )

        self.assertEqual(self.input_file.read_text(encoding="utf-8"), original)

    def test_existing_non_state_file_is_not_overwritten(self) -> None:
        program = self._program("exit 0")
        state_file = self.root / "state.json"
        state_file.write_text("not a Traversal state\n", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "无法读取 Traversal 状态文件"):
            PrototypeWorkflow().run(
                PrototypeWorkflowConfig(
                    root=self.root,
                    extensions=(".inp",),
                    software="orca",
                    executable=program,
                    state_file=state_file,
                )
            )

        self.assertEqual(
            state_file.read_text(encoding="utf-8"), "not a Traversal state\n"
        )

    def test_each_task_transition_is_persisted(self) -> None:
        program = self._program("echo 'ORCA TERMINATED NORMALLY'")
        snapshots = []
        original_save = JsonStateStore.save

        def capture(store, snapshot):
            snapshots.append(
                (snapshot.status.value, snapshot.task_results[0].status.value)
            )
            original_save(store, snapshot)

        with patch.object(JsonStateStore, "save", new=capture):
            PrototypeWorkflow().run(
                PrototypeWorkflowConfig(
                    root=self.root,
                    extensions=(".inp",),
                    software="orca",
                    executable=program,
                    state_file=self.root / "state.json",
                    execute=True,
                    success_markers=("ORCA TERMINATED NORMALLY",),
                )
            )

        self.assertEqual(
            snapshots,
            [
                ("planned", "planned"),
                ("running", "running"),
                ("running", "success"),
                ("completed", "success"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
