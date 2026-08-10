from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chem_traversal.modules import (
    VmdTachyonRenderer,
    VmdVisualizationRequest,
    VmdVisualizationStatus,
)


class VmdTachyonRendererTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.structure = self.root / "water.xyz"
        self.structure.write_text("3\nwater\nO 0 0 0\nH 0 0 1\nH 1 0 0\n", encoding="utf-8")
        self.home = self.root / "home"
        self.home.mkdir()

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def _program(self, name: str, body: str) -> Path:
        program = self.root / name
        program.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        program.chmod(0o755)
        return program

    def _request(self, **overrides) -> VmdVisualizationRequest:
        values = {
            "structure_file": self.structure,
            "work_directory": self.root / "render",
            "script_file": Path("render.vmd"),
            "scene_file": Path("scene.dat"),
            "image_file": Path("image.tga"),
            "log_file": Path("render.log"),
            "vmdrc_path": self.home / ".vmdrc",
            "startup_commands": "display projection Orthographic\n",
            "overwrite_outputs": True,
        }
        values.update(overrides)
        return VmdVisualizationRequest(**values)

    def test_injects_startup_commands_without_modifying_vmdrc(self) -> None:
        vmd = self._program(
            "vmd",
            "script=''\n"
            "while [ \"$#\" -gt 0 ]; do\n"
            "  if [ \"$1\" = '-e' ]; then shift; script=\"$1\"; fi\n"
            "  shift\n"
            "done\n"
            "scene=$(sed -n 's/^render Tachyon \"\\(.*\\)\"/\\1/p' \"$script\")\n"
            "mkdir -p \"$(dirname \"$scene\")\"\n"
            "echo scene > \"$scene\"\n"
            "echo vmd-ok\n",
        )
        tachyon = self._program(
            "tachyon",
            "out=''\n"
            "while [ \"$#\" -gt 0 ]; do\n"
            "  if [ \"$1\" = '-o' ]; then shift; out=\"$1\"; fi\n"
            "  shift\n"
            "done\n"
            "mkdir -p \"$(dirname \"$out\")\"\n"
            "echo image > \"$out\"\n"
            "echo tachyon-ok\n",
        )
        self.home.joinpath(".vmdrc").write_text("old settings\n", encoding="utf-8")
        request = self._request(vmd_executable=vmd, tachyon_executable=tachyon)

        result = VmdTachyonRenderer().render(request)

        self.assertEqual(result.status, VmdVisualizationStatus.SUCCESS)
        self.assertTrue(result.rendered)
        self.assertTrue(request.scene_file.is_file())
        self.assertTrue(request.image_file.is_file())
        self.assertFalse(result.vmdrc_updated)
        self.assertEqual(
            request.vmdrc_path.read_text(encoding="utf-8"),
            "old settings\n",
        )
        self.assertTrue(
            request.script_file.read_text(encoding="utf-8").startswith(
                "display projection Orthographic\n"
            )
        )
        log = request.log_file.read_text(encoding="utf-8")
        self.assertIn("vmd-ok", log)
        self.assertIn("tachyon-ok", log)

    def test_missing_tachyon_stops_after_scene_export(self) -> None:
        vmd = self._program(
            "vmd",
            "script=''\n"
            "while [ \"$#\" -gt 0 ]; do\n"
            "  if [ \"$1\" = '-e' ]; then shift; script=\"$1\"; fi\n"
            "  shift\n"
            "done\n"
            "scene=$(sed -n 's/^render Tachyon \"\\(.*\\)\"/\\1/p' \"$script\")\n"
            "mkdir -p \"$(dirname \"$scene\")\"\n"
            "echo scene > \"$scene\"\n",
        )
        request = self._request(
            vmd_executable=vmd,
            tachyon_executable=self.root / "missing_tachyon",
        )

        result = VmdTachyonRenderer().render(request)

        self.assertEqual(result.status, VmdVisualizationStatus.SCENE_EXPORTED)
        self.assertTrue(result.successful)
        self.assertFalse(result.rendered)
        self.assertTrue(request.scene_file.is_file())
        self.assertFalse(request.image_file.exists())
        self.assertEqual(result.tachyon_command, ())

    def test_missing_vmd_blocks_all_work(self) -> None:
        request = self._request(vmd_executable=self.root / "missing_vmd")

        result = VmdTachyonRenderer().render(request)

        self.assertEqual(result.status, VmdVisualizationStatus.VMD_NOT_FOUND)
        self.assertFalse(request.script_file.exists())
        self.assertFalse(request.scene_file.exists())

    def test_existing_outputs_require_overwrite_flag(self) -> None:
        vmd = self._program("vmd", "echo should-not-run\n")
        request = self._request(vmd_executable=vmd, overwrite_outputs=False)
        request.scene_file.parent.mkdir(parents=True, exist_ok=True)
        request.scene_file.write_text("old scene\n", encoding="utf-8")

        result = VmdTachyonRenderer().render(request)

        self.assertEqual(result.status, VmdVisualizationStatus.INVALID_REQUEST)
        self.assertEqual(request.scene_file.read_text(encoding="utf-8"), "old scene\n")

    def test_vmd_failure_is_reported(self) -> None:
        vmd = self._program("vmd", "echo failed\nexit 7\n")
        request = self._request(vmd_executable=vmd)

        result = VmdTachyonRenderer().render(request)

        self.assertEqual(result.status, VmdVisualizationStatus.VMD_FAILED)
        self.assertEqual(result.vmd_return_code, 7)

    def test_overwrite_removes_stale_scene_before_validation(self) -> None:
        vmd = self._program("vmd", "echo no-scene-created\n")
        request = self._request(vmd_executable=vmd)
        request.scene_file.parent.mkdir(parents=True, exist_ok=True)
        request.scene_file.write_text("old scene\n", encoding="utf-8")

        result = VmdTachyonRenderer().render(request)

        self.assertEqual(result.status, VmdVisualizationStatus.SCENE_MISSING)
        self.assertFalse(request.scene_file.exists())

    def test_existing_log_is_preserved_without_overwrite(self) -> None:
        vmd = self._program("vmd", "echo should-not-run\n")
        request = self._request(vmd_executable=vmd, overwrite_outputs=False)
        request.log_file.parent.mkdir(parents=True, exist_ok=True)
        request.log_file.write_text("历史日志", encoding="utf-8")

        result = VmdTachyonRenderer().render(request)

        self.assertEqual(result.status, VmdVisualizationStatus.INVALID_REQUEST)
        self.assertEqual(request.log_file.read_text(encoding="utf-8"), "历史日志")

    def test_outputs_must_be_distinct(self) -> None:
        with self.assertRaisesRegex(ValueError, "路径必须互不相同"):
            self._request(scene_file=Path("same.out"), log_file=Path("same.out"))


if __name__ == "__main__":
    unittest.main()
