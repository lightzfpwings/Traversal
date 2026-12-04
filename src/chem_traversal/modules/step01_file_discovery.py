"""文件发现模块：查找计算输入文件，但不执行任何计算软件。"""

from __future__ import annotations

from dataclasses import dataclass
from os import walk
from pathlib import Path


@dataclass(frozen=True)
class DiscoveryConfig:
    """一次文件发现任务所需的配置。

    Attributes:
        root: 扫描起始目录。
        extensions: 需要匹配的扩展名，例如 (".inp", ".gjf")。
        recursive: 是否递归扫描所有下级目录。
        leaf_directories_only: 是否只处理不含子目录的叶子目录。
        include_hidden: 是否包含名称以点开头的 Linux 隐藏文件或目录。
    """

    root: Path
    extensions: tuple[str, ...]
    recursive: bool = True
    leaf_directories_only: bool = False
    include_hidden: bool = False

    def __post_init__(self) -> None:
        """在 dataclass 自动初始化完成后校验并整理用户配置。"""

        root = Path(self.root).expanduser()
        # 统一扩展名格式并在保持输入顺序的同时去重。
        normalized_extensions = tuple(
            dict.fromkeys(self._normalize_extension(value) for value in self.extensions)
        )

        if not normalized_extensions:
            raise ValueError("至少需要提供一个文件扩展名")

        object.__setattr__(self, "root", root)
        object.__setattr__(self, "extensions", normalized_extensions)

    @staticmethod
    def _normalize_extension(value: str) -> str:
        """把 inp 和 .inp 统一转换成 .inp。"""

        extension = value.strip()
        if not extension:
            raise ValueError("文件扩展名不能为空")
        return extension if extension.startswith(".") else f".{extension}"


@dataclass(frozen=True)
class DiscoveredFile:
    """一个被发现的计算输入文件及其标准化元数据。

    这些字段构成当前模块传递给后续模块的数据契约。后续的输入检查、
    命令执行和结果分析模块不需要再次拆分文件路径。
    """

    # 文件绝对路径。
    path: Path
    # 文件相对于扫描根目录的路径，便于生成任务编号和日志。
    relative_path: Path
    # 文件所在目录，后续执行计算时通常作为工作目录。
    directory: Path
    filename: str
    # 不含最后一个扩展名的文件名，例如 water.inp 对应 water。
    prefix: str
    extension: str


class FileDiscovery:
    """发现符合条件的文件，并向后续模块返回结构化元数据。"""

    def discover(self, config: DiscoveryConfig) -> list[DiscoveredFile]:
        """按照配置扫描目录，并以稳定顺序返回发现结果。"""

        root = config.root.resolve()
        self._validate_root(root)
        extensions = set(config.extensions)
        results: list[DiscoveredFile] = []

        for directory, subdirectories, filenames in walk(
            root, onerror=self._raise_scan_error, followlinks=False
        ):
            has_subdirectories = bool(subdirectories)
            if not config.recursive:
                subdirectories.clear()
            elif not config.include_hidden:
                subdirectories[:] = [
                    name for name in subdirectories if not name.startswith(".")
                ]
            if config.leaf_directories_only and has_subdirectories:
                continue

            parent = Path(directory)
            for filename in filenames:
                if not config.include_hidden and filename.startswith("."):
                    continue
                path = parent / filename
                extension = path.suffix
                if (
                    extension not in extensions or path.is_symlink() or not path.is_file()
                ):
                    continue
                results.append(
                    DiscoveredFile(
                        path=path,
                        relative_path=path.relative_to(root),
                        directory=parent,
                        filename=filename,
                        prefix=path.stem,
                        extension=extension,
                    )
                )

        return sorted(results, key=lambda item: str(item.relative_path))

    @staticmethod
    def _validate_root(root: Path) -> None:
        """提前检查根路径，给调用者返回明确错误，而不是空任务列表。"""

        if not root.exists():
            raise FileNotFoundError(f"扫描根目录不存在：{root}")
        if not root.is_dir():
            raise NotADirectoryError(f"扫描根路径不是目录：{root}")

    @staticmethod
    def _raise_scan_error(error: OSError) -> None:
        """扫描失败时向调用者报告，以免按不完整的输入清单执行。"""

        raise error
