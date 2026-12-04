# Changelog

版本遵循 PEP 440。

## 0.1.3 - 2026-12-03

初代维护线补丁版，兼容原有 CLI、Python API 和批次目录。

- ORCA 版本探测在空临时目录运行，只有版本横幅与已知的 `--version` 输入错误均匹配时才接受退出码 2。
- 校验任务目录、清单及日志路径，拒绝重叠任务、符号链接和路径冲突。恢复时同时检查输出标志与成功退出记录。
- 分块扫描计算输出中的标志，避免将大输出一次性读入内存；中断本地运行时终止计算子进程。
- 将旧预检与单任务脚本接入统一 CLI，构建 zipapp 时过滤隐藏文件和缓存。
- 更新中英文安装、升级及回滚手册，并提供 ORCA 批处理上手教程。

## 0.1.2 - 2026-08-12

初代维护线的兼容批次升级版。

### Added

- `prepare-jobs`：递归发现输入，并按相对路径安全复制为“一任务一目录”；
- `run-batch`：预检一次后顺序运行 ORCA/CP2K 任务；
- 原子写入 `batch-manifest.json` 和逐任务更新的 `batch-summary.json`；
- 已成功任务恢复跳过、未验证输出阻塞，以及 `--rerun-failed` 可恢复归档；
- `Traversal.prepare_jobs()`、`Traversal.run_batch()` 和对应 Python 数据契约；
- wheel、源码、离线 wheel 和 `.pyz` 的原位升级与回滚文档。

### Fixed

- ORCA 6.1.1 显示版本横幅后因把 `--version` 视为输入文件而返回退出码 2，
  过去被错误判断为 `version_check_failed`；现在只有识别到 ORCA 官方版本横幅时才接受
  已知探测退出码 0 或 2。
- 输入、输出、执行日志、预检日志、批次清单和摘要的路径碰撞现在会在任何归档、复制或
  科学进程启动前被拒绝；任务目录符号链接不能把写入引出 jobs 根目录。

### Compatibility

- 保留 `discover`、`check-environment`/`check`、`run-local`、`run-multiwfn`、
  `Traversal` 门面和七个初代科学模块的现有入口；
- 已部署 `0.1.1` 的环境可以使用 `pip install --upgrade` 原位升级，不要求先卸载。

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
