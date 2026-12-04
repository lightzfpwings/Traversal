from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chem_traversal.modules import DiscoveryConfig, FileDiscovery


class FileDiscoveryTest(unittest.TestCase):
    def setUp(self) -> None:
        # 每项测试都使用独立临时目录，不接触用户的真实计算文件。
        self.temporary_directory = TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.discovery = FileDiscovery()

    def tearDown(self) -> None:
        # 测试结束后自动删除临时目录和其中创建的样例文件。
        self.temporary_directory.cleanup()

    def test_discovers_matching_files_recursively(self) -> None:
        """验证递归扫描、扩展名筛选、排序和文件前缀。"""

        # 构造：根目录一个 inp，下级目录一个 inp 和一个无关 xyz。
        (self.root / "top.inp").touch()
        nested = self.root / "nested"
        nested.mkdir()
        (nested / "water.inp").touch()
        (nested / "ignore.xyz").touch()

        results = self.discovery.discover(
            DiscoveryConfig(root=self.root, extensions=("inp",))
        )

        self.assertEqual(
            [item.relative_path for item in results],
            [Path("nested/water.inp"), Path("top.inp")],
        )
        self.assertEqual(results[0].prefix, "water")

    def test_leaf_only_excludes_files_in_parent_directories(self) -> None:
        """验证叶子目录模式不会处理仍含子目录的父目录。"""

        (self.root / "parent.inp").touch()
        leaf = self.root / "leaf"
        leaf.mkdir()
        (leaf / "child.inp").touch()

        results = self.discovery.discover(
            DiscoveryConfig(
                root=self.root,
                extensions=(".inp",),
                leaf_directories_only=True,
            )
        )

        self.assertEqual(
            [item.relative_path for item in results], [Path("leaf/child.inp")]
        )

    def test_hidden_paths_are_optional(self) -> None:
        """验证隐藏路径默认排除，但可以通过配置显式包含。"""

        hidden = self.root / ".cache"
        hidden.mkdir()
        (hidden / "hidden.inp").touch()

        default_results = self.discovery.discover(
            DiscoveryConfig(root=self.root, extensions=(".inp",))
        )
        hidden_results = self.discovery.discover(
            DiscoveryConfig(
                root=self.root,
                extensions=(".inp",),
                include_hidden=True,
            )
        )

        self.assertEqual(default_results, [])
        self.assertEqual(len(hidden_results), 1)

    def test_links_do_not_duplicate_inputs_or_extend_the_scan(self) -> None:
        files = self.root / "files"
        files.mkdir()
        source = files / "water.inp"
        source.touch()
        outside = self.root / "outside.inp"
        outside.touch()
        (files / "alias.inp").symlink_to(source)
        (files / "outside.inp").symlink_to(outside)
        (files / "missing.inp").symlink_to(self.root / "missing.inp")

        results = self.discovery.discover(DiscoveryConfig(files, (".inp",)))

        self.assertEqual([item.relative_path for item in results], [Path("water.inp")])

    def test_rejects_missing_root(self) -> None:
        """验证根目录不存在时返回明确异常。"""

        with self.assertRaises(FileNotFoundError):
            self.discovery.discover(
                DiscoveryConfig(root=self.root / "missing", extensions=(".inp",))
            )


if __name__ == "__main__":
    unittest.main()
