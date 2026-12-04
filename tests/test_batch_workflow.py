from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from chem_traversal.batch import (
    BatchExecutionConfig,
    BatchTaskStatus,
    JobPreparationConfig,
    JobPreparationStatus,
    JobPreparer,
    SequentialBatchRunner,
)
from chem_traversal.modules import PreflightResult, PreflightStatus


class JobPreparerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.inputs = self.root / "files"
        self.jobs = self.root / "jobs"
        self.inputs.mkdir()

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_prepares_flat_and_nested_inputs_without_moving_sources(self) -> None:
        nested = self.inputs / "group"
        nested.mkdir()
        water = self.inputs / "water.inp"
        methane = nested / "methane.inp"
        water.write_text("water\n", encoding="utf-8")
        methane.write_text("methane\n", encoding="utf-8")

        result = JobPreparer().prepare(
            JobPreparationConfig(self.inputs, self.jobs)
        )

        self.assertEqual([job.task_id for job in result.jobs], ["group/methane", "water"])
        self.assertTrue(water.is_file())
        self.assertTrue(methane.is_file())
        self.assertEqual(
            (self.jobs / "water" / "water.inp").read_text(encoding="utf-8"),
            "water\n",
        )
        self.assertEqual(
            (self.jobs / "group" / "methane" / "methane.inp").read_text(
                encoding="utf-8"
            ),
            "methane\n",
        )
        manifest = json.loads(result.manifest_file.read_text(encoding="utf-8"))
        self.assertEqual(manifest["job_count"], 2)
        self.assertEqual(manifest["copied_count"], 2)

    def test_identical_existing_inputs_are_reused_idempotently(self) -> None:
        (self.inputs / "water.inp").write_text("water\n", encoding="utf-8")
        preparer = JobPreparer()
        preparer.prepare(JobPreparationConfig(self.inputs, self.jobs))

        second = preparer.prepare(JobPreparationConfig(self.inputs, self.jobs))

        self.assertEqual(second.copied_count, 0)
        self.assertEqual(second.reused_count, 1)
        self.assertEqual(
            second.jobs[0].preparation_status, JobPreparationStatus.REUSED
        )

    def test_changed_source_never_overwrites_prepared_input(self) -> None:
        source = self.inputs / "water.inp"
        source.write_text("original\n", encoding="utf-8")
        preparer = JobPreparer()
        preparer.prepare(JobPreparationConfig(self.inputs, self.jobs))
        source.write_text("changed\n", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "拒绝覆盖"):
            preparer.prepare(JobPreparationConfig(self.inputs, self.jobs))

        self.assertEqual(
            (self.jobs / "water" / "water.inp").read_text(encoding="utf-8"),
            "original\n",
        )

    def test_jobs_root_inside_input_root_is_rejected(self) -> None:
        (self.inputs / "water.inp").write_text("water\n", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "不能位于输入根目录内部"):
            JobPreparer().prepare(
                JobPreparationConfig(self.inputs, self.inputs / "jobs")
            )

    def test_symlink_cannot_redirect_task_outside_jobs_root(self) -> None:
        nested = self.inputs / "group"
        nested.mkdir()
        (nested / "water.inp").write_text("water\n", encoding="utf-8")
        self.jobs.mkdir()
        outside = self.root / "outside"
        outside.mkdir()
        try:
            (self.jobs / "group").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symbolic links are not available")

        with self.assertRaisesRegex(ValueError, "越过 jobs 根目录"):
            JobPreparer().prepare(JobPreparationConfig(self.inputs, self.jobs))

        self.assertEqual(list(outside.iterdir()), [])

    def test_manifest_must_stay_outside_task_directories(self) -> None:
        (self.inputs / "water.inp").write_text("water\n", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "清单路径与任务目录"):
            JobPreparer().prepare(
                JobPreparationConfig(
                    self.inputs,
                    self.jobs,
                    manifest_file=self.jobs / "water" / "manifest.json",
                )
            )

        self.assertFalse(self.jobs.exists())

    def test_manifest_cannot_escape_jobs_root(self) -> None:
        with self.assertRaisesRegex(ValueError, "清单必须位于 jobs 根目录内部"):
            JobPreparationConfig(
                self.inputs,
                self.jobs,
                manifest_file=self.root / "manifest.json",
            )

    def test_nested_task_directories_are_rejected_before_copy(self) -> None:
        (self.inputs / "water.inp").touch()
        nested = self.inputs / "water"
        nested.mkdir()
        (nested / "methane.inp").touch()

        with self.assertRaisesRegex(ValueError, "任务目录不能互相嵌套"):
            JobPreparer().prepare(JobPreparationConfig(self.inputs, self.jobs))

        self.assertFalse(self.jobs.exists())

    def test_manifest_cannot_occupy_directory_needed_by_a_task(self) -> None:
        group = self.inputs / "group"
        group.mkdir()
        (group / "water.inp").touch()

        with self.assertRaisesRegex(ValueError, "清单路径与任务目录"):
            JobPreparer().prepare(
                JobPreparationConfig(self.inputs, self.jobs, manifest_file=Path("group"))
            )

        self.assertFalse(self.jobs.exists())

    def test_prepared_input_cannot_be_a_link_to_the_source(self) -> None:
        source = self.inputs / "water.inp"
        source.touch()
        target = self.jobs / "water" / "water.inp"
        target.parent.mkdir(parents=True)
        target.symlink_to(source)

        with self.assertRaisesRegex(ValueError, "任务输入目标不能是符号链接"):
            JobPreparer().prepare(JobPreparationConfig(self.inputs, self.jobs))

        self.assertTrue(target.is_symlink())


class SequentialBatchRunnerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.inputs = self.root / "files"
        self.jobs = self.root / "jobs"
        self.inputs.mkdir()
        (self.inputs / "b.inp").write_text("B\n", encoding="utf-8")
        (self.inputs / "a.inp").write_text("A\n", encoding="utf-8")
        self.preparation = JobPreparer().prepare(
            JobPreparationConfig(self.inputs, self.jobs)
        )
        self.preflight = PreflightResult(
            software="orca",
            status=PreflightStatus.READY,
            executable=Path(sys.executable).resolve(),
            message="mock ready",
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def _config(self, **overrides) -> BatchExecutionConfig:
        values = {
            "software": "orca",
            "summary_file": self.jobs / "batch-summary.json",
            "argument_template": (
                "-c",
                "import sys; print('BATCH_OK', sys.argv[1])",
                "{input_name}",
            ),
            "required_markers": ("BATCH_OK",),
        }
        values.update(overrides)
        return BatchExecutionConfig(**values)

    def test_runs_all_jobs_in_stable_order_and_updates_summary(self) -> None:
        result = SequentialBatchRunner().run(
            self.preflight, self.preparation, self._config()
        )

        self.assertTrue(result.successful)
        self.assertEqual([task.task_id for task in result.tasks], ["a", "b"])
        self.assertEqual(
            [task.status for task in result.tasks],
            [BatchTaskStatus.SUCCESS, BatchTaskStatus.SUCCESS],
        )
        self.assertIn("a.inp", (self.jobs / "a" / "a.out").read_text())
        summary = json.loads(result.summary_file.read_text(encoding="utf-8"))
        self.assertEqual(summary["counts"]["success"], 2)
        self.assertEqual(summary["counts"]["pending"], 0)

    def test_successful_existing_outputs_are_skipped_on_resume(self) -> None:
        first = SequentialBatchRunner().run(
            self.preflight, self.preparation, self._config()
        )
        self.assertTrue(first.successful)

        second = SequentialBatchRunner().run(
            self.preflight, self.preparation, self._config()
        )

        self.assertTrue(second.successful)
        self.assertEqual(
            [task.status for task in second.tasks],
            [BatchTaskStatus.SKIPPED_SUCCESS, BatchTaskStatus.SKIPPED_SUCCESS],
        )

    def test_process_failure_does_not_hide_later_success(self) -> None:
        config = self._config(
            argument_template=(
                "-c",
                (
                    "import sys; "
                    "sys.exit(7) if sys.argv[1] == 'a.inp' "
                    "else print('BATCH_OK')"
                ),
                "{input_name}",
            )
        )

        result = SequentialBatchRunner().run(
            self.preflight, self.preparation, config
        )

        self.assertFalse(result.successful)
        self.assertEqual(result.tasks[0].status, BatchTaskStatus.FAILED)
        self.assertEqual(result.tasks[0].return_code, 7)
        self.assertEqual(result.tasks[1].status, BatchTaskStatus.SUCCESS)

    def test_failed_process_with_success_marker_is_blocked_on_resume(self) -> None:
        runner = SequentialBatchRunner()
        config = self._config(
            argument_template=("-c", "import sys; print('BATCH_OK'); sys.exit(7)")
        )
        first = runner.run(self.preflight, self.preparation, config)
        self.assertEqual(first.tasks[0].status, BatchTaskStatus.FAILED)

        second = runner.run(self.preflight, self.preparation, self._config())

        self.assertEqual(
            [task.status for task in second.tasks],
            [BatchTaskStatus.BLOCKED_EXISTING_OUTPUT] * 2,
        )

    def test_output_without_an_execution_record_is_blocked(self) -> None:
        output = self.preparation.jobs[0].output_file
        output.write_text("BATCH_OK\n", encoding="utf-8")

        result = SequentialBatchRunner().run(self.preflight, self.preparation, self._config())

        self.assertEqual(result.tasks[0].status, BatchTaskStatus.BLOCKED_EXISTING_OUTPUT)
        self.assertEqual(output.read_text(encoding="utf-8"), "BATCH_OK\n")

    def test_changed_prepared_input_is_rejected_before_execution(self) -> None:
        self.preparation.jobs[1].input_file.write_text("changed\n", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "偏离准备清单"):
            SequentialBatchRunner().run(self.preflight, self.preparation, self._config())

        self.assertFalse(self.preparation.jobs[0].output_file.exists())
        self.assertFalse(self._config().summary_file.exists())

    def test_batch_output_cannot_be_redirected_by_a_dangling_link(self) -> None:
        outside = self.root / "outside.out"
        self.preparation.jobs[0].output_file.symlink_to(outside)

        with self.assertRaisesRegex(ValueError, "不能是符号链接"):
            SequentialBatchRunner().run(self.preflight, self.preparation, self._config())

        self.assertFalse(outside.exists())

    def test_stop_on_failure_leaves_remaining_tasks_pending(self) -> None:
        config = self._config(
            argument_template=("-c", "import sys; sys.exit(7)", "{input_name}"),
            stop_on_failure=True,
        )

        result = SequentialBatchRunner().run(
            self.preflight, self.preparation, config
        )

        self.assertEqual(result.tasks[0].status, BatchTaskStatus.FAILED)
        self.assertEqual(result.tasks[1].status, BatchTaskStatus.PENDING)
        summary = json.loads(result.summary_file.read_text(encoding="utf-8"))
        self.assertEqual(summary["counts"]["failed"], 1)
        self.assertEqual(summary["counts"]["pending"], 1)

    def test_invalid_existing_output_is_blocked_without_overwrite(self) -> None:
        output = self.jobs / "a" / "a.out"
        output.write_text("partial output\n", encoding="utf-8")

        result = SequentialBatchRunner().run(
            self.preflight, self.preparation, self._config()
        )

        self.assertFalse(result.successful)
        self.assertEqual(
            result.tasks[0].status, BatchTaskStatus.BLOCKED_EXISTING_OUTPUT
        )
        self.assertEqual(output.read_text(encoding="utf-8"), "partial output\n")
        self.assertEqual(result.tasks[1].status, BatchTaskStatus.SUCCESS)

    def test_rerun_failed_archives_previous_artifacts(self) -> None:
        workdir = self.jobs / "a"
        (workdir / "a.out").write_text("partial output\n", encoding="utf-8")
        (workdir / "old.gbw").write_text("old artifact\n", encoding="utf-8")

        result = SequentialBatchRunner().run(
            self.preflight,
            self.preparation,
            self._config(rerun_failed=True),
        )

        self.assertTrue(result.successful)
        self.assertEqual(result.tasks[0].status, BatchTaskStatus.SUCCESS)
        archives = list((workdir / ".previous").glob("*/a.out"))
        self.assertEqual(len(archives), 1)
        self.assertEqual(archives[0].read_text(), "partial output\n")
        self.assertEqual(len(list((workdir / ".previous").glob("*/old.gbw"))), 1)

    def test_summary_cannot_escape_or_collide_with_task_paths(self) -> None:
        runner = SequentialBatchRunner()

        with self.assertRaisesRegex(ValueError, "摘要必须位于 jobs 根目录内部"):
            runner.run(
                self.preflight,
                self.preparation,
                self._config(summary_file=self.root / "summary.json"),
            )
        with self.assertRaisesRegex(ValueError, "摘要路径与任务目录"):
            runner.run(
                self.preflight,
                self.preparation,
                self._config(summary_file=self.jobs / "a" / "summary.json"),
            )

        self.assertFalse((self.root / "summary.json").exists())


if __name__ == "__main__":
    unittest.main()
