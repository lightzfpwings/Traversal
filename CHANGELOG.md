# Changelog

版本遵循 PEP 440；预发布版本不视为生产稳定版本。

## 0.2.0a2.dev1 - 2026-08-11

Alpha 2 的封装开发快照。

### Added

- 顶层 `Traversal` Python 门面，统一暴露当前工作流和七个已测试旧模块。
- `discover`、`check-environment`、`run-local`、`run-multiwfn` 直接 CLI 子命令。
- 基于标准库 `zipapp` 的单文件 `.pyz` 构建脚本。
- Python 门面、直接 CLI、`.pyz` 版本与退出码回归测试。

### Changed

- wheel、源码、Python API 与 `.pyz` 的中英文安装和调用说明保持一致。
- `run-local` CLI 要求成功标志，或显式接受仅按退出码验证。

## 0.2.0a2.dev0 - 2026-08-10

Alpha 2 的首个安全修复开发快照。

### Added

- 规划器任务 ID、输入、输出和日志路径碰撞门禁。
- 状态文件 Schema 识别，以及输入、产物和可执行文件别名保护。
- 输出与日志的独立显式覆盖选项。
- 规划、状态路径、旧产物新鲜度和用户文件保护回归测试。
- 中英文用户手册和中英文入门教程。

### Changed

- 每个任务结束或被跳过后立即保存状态快照。
- 波函数、Multiwfn 和 VMD 在覆盖模式下先清除旧预期产物。
- VMD 启动命令改为注入本次 Tcl 脚本，不再修改用户 `.vmdrc`。

### Fixed

- 阻止状态 JSON 覆盖原始输入或任意已有文件。
- 阻止日志覆盖已经通过验证的科学输出。
- 阻止后缀中的路径穿越和同 stem 多扩展名输入产物碰撞。
- 拒绝分支不再覆盖已有执行、Multiwfn、波函数或 VMD 日志。

## 0.2.0a1 - 2026-08-10

架构雏形首版。

### Added

- 软件、架构和状态 Schema 独立版本标识。
- `TaskSpec`、`WorkflowPlan`、`TaskResult`、`WorkflowSnapshot` 数据契约。
- 简单任务规划器和顺序工作流编排器。
- 原子 JSON 状态存储。
- `chem-traversal prototype` 与 `python -m chem_traversal` 统一入口。
- 发现、规划、预检、演练及可选顺序执行的跨模块链路。
- LLM 提案接口占位，但未接入任何模型。

### Compatibility

- 保留原有七个 `stepNN_` 模块和三个脚本。
- 继续支持 Python 3.9 及以上。
- 默认演练，不会自动启动专业计算软件。

## 0.1.0

- 文件发现、环境预检、本地执行、波函数导出、Multiwfn、结果解析和
  VMD/Tachyon 模块原型。
