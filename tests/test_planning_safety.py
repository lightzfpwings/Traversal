from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chem_traversal.modules import DiscoveredFile
from chem_traversal.planning import SimpleTaskPlanner


class SimpleTaskPlannerSafetyTest(unittest.TestCase):
    def _file(self, root: Path, name: str) -> DiscoveredFile:
        path = root / name
        suffix = path.suffix
        return DiscoveredFile(
            path=path,
            relative_path=Path(name),
            directory=root,
            filename=name,
            prefix=name[: -len(suffix)],
            extension=suffix,
        )

    def test_same_stem_inputs_cannot_share_artifacts(self) -> None:
        with TemporaryDirectory() as raw:
            root = Path(raw)
            files = [self._file(root, "water.inp"), self._file(root, "water.xyz")]

            with self.assertRaisesRegex(ValueError, "任务产物路径冲突"):
                SimpleTaskPlanner().build(files, "orca", root)

    def test_suffix_cannot_escape_work_directory(self) -> None:
        with TemporaryDirectory() as raw:
            root = Path(raw)

            with self.assertRaisesRegex(ValueError, "不能包含路径分隔符"):
                SimpleTaskPlanner().build(
                    [self._file(root, "water.inp")],
                    "orca",
                    root,
                    output_suffix="/../../escape.out",
                )

    def test_output_and_log_suffixes_must_be_distinct(self) -> None:
        with TemporaryDirectory() as raw:
            root = Path(raw)

            with self.assertRaisesRegex(ValueError, "不能相同"):
                SimpleTaskPlanner().build(
                    [self._file(root, "water.inp")],
                    "orca",
                    root,
                    output_suffix=".out",
                    log_suffix=".out",
                )

    def test_artifact_cannot_alias_input(self) -> None:
        with TemporaryDirectory() as raw:
            root = Path(raw)

            with self.assertRaisesRegex(ValueError, "任务产物路径冲突"):
                SimpleTaskPlanner().build(
                    [self._file(root, "water.inp")],
                    "orca",
                    root,
                    output_suffix=".inp",
                )


if __name__ == "__main__":
    unittest.main()
