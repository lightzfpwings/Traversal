# Changelog

版本遵循 PEP 440。

## 0.1.1 - 2026-08-11

初代 `v0.1.0` 的最小封装维护版。

### Added

- 顶层 `Traversal` Python API 门面，覆盖全部七个初代模块；
- `chem-traversal` 与 `python -m chem_traversal` 统一命令入口；
- 文件发现、环境预检、本地执行和 Multiwfn 子命令；
- 标准库 `.pyz` 独立封装程序构建脚本；
- 中英文完整用户手册；
- 封装 API、CLI 和参数转发测试。

### Changed

- 包版本改由 `chem_traversal.version` 统一维护；
- sdist 显式包含文档、兼容脚本和测试；
- 保留原有七模块实现和三个脚本，不改变其科学逻辑。

## 0.1.0

- 初代文件发现、环境预检、本地执行、波函数导出、Multiwfn、结果解析和
  VMD/Tachyon 模块原型。
