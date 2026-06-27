"""文件发现模块：查找计算输入文件，但不执行任何计算软件。"""

# 延迟解析类型注解，便于类型之间互相引用，也保持对 Python 3.9 的兼容。
from __future__ import annotations

# dataclass 用于自动生成初始化、比较和打印等常用方法。
from dataclasses import dataclass
# Path 提供跨平台的路径操作；部署到 Linux 时不需要手工拼接 "/"。
from pathlib import Path


# frozen=True 表示配置创建后不能被随意修改，避免一次任务执行期间配置漂移。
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

        # expanduser 将 Linux 路径中的 "~" 展开为用户主目录。
        root = Path(self.root).expanduser()
        # 统一扩展名格式并在保持输入顺序的同时去重。
        normalized_extensions = tuple(
            dict.fromkeys(self._normalize_extension(value) for value in self.extensions)
        )

        if not normalized_extensions:
            raise ValueError("至少需要提供一个文件扩展名")

        # frozen=True 禁止普通赋值，因此使用 object.__setattr__ 写入规范化结果。
        object.__setattr__(self, "root", root)
        object.__setattr__(self, "extensions", normalized_extensions)

    @staticmethod
    def _normalize_extension(value: str) -> str:
        """把 inp 和 .inp 统一转换成 .inp。"""

        # 去掉用户输入前后的空格，避免 " inp " 无法匹配文件。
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

        # resolve 生成规范化绝对路径，避免后续模块受当前工作目录影响。
        root = config.root.resolve()
        self._validate_root(root)

        # rglob 用于递归扫描，glob 只读取根目录的直接子项。
        candidates = root.rglob("*") if config.recursive else root.glob("*")
        results: list[DiscoveredFile] = []

        for path in candidates:
            # 只接收普通文件，目录和其他非文件条目不进入任务列表。
            if not path.is_file():
                continue
            # Linux 文件名区分大小写，因此 .inp 与 .INP 默认视为不同扩展名。
            if path.suffix not in config.extensions:
                continue
            # 默认排除隐藏路径；明确开启 include_hidden 后才接收。
            if not config.include_hidden and self._is_hidden(path, root):
                continue
            # 启用叶子目录模式后，父目录中只要还有子目录就跳过该文件。
            if config.leaf_directories_only and self._has_subdirectory(path.parent):
                continue

            resolved_path = path.resolve()
            # 将 Path 的各项信息一次拆分好，构造传给后续模块的数据对象。
            results.append(
                DiscoveredFile(
                    path=resolved_path,
                    # relative_to 只移除根目录部分，不会丢失下级目录结构。
                    relative_path=resolved_path.relative_to(root),
                    directory=resolved_path.parent,
                    filename=resolved_path.name,
                    # path.stem 对多后缀文件含义可能不直观，这里明确删除最后一个后缀。
                    prefix=resolved_path.name[: -len(resolved_path.suffix)],
                    extension=resolved_path.suffix,
                )
            )

        # 文件系统遍历顺序不固定；排序后可保证批次执行顺序可以复现。
        return sorted(results, key=lambda item: str(item.relative_path))

    @staticmethod
    def _validate_root(root: Path) -> None:
        """提前检查根路径，给调用者返回明确错误，而不是空任务列表。"""

        if not root.exists():
            raise FileNotFoundError(f"扫描根目录不存在：{root}")
        if not root.is_dir():
            raise NotADirectoryError(f"扫描根路径不是目录：{root}")

    @staticmethod
    def _is_hidden(path: Path, root: Path) -> bool:
        # 路径中任意一层以点开头，都按照 Linux 隐藏路径处理。
        relative_parts = path.relative_to(root).parts
        return any(part.startswith(".") for part in relative_parts)

    @staticmethod
    def _has_subdirectory(directory: Path) -> bool:
        """判断给定目录是否至少包含一个直接子目录。"""

        # any 遇到第一个子目录就停止，不需要完整读取整个目录。
        return any(child.is_dir() for child in directory.iterdir())
