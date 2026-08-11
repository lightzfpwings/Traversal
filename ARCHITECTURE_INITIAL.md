# Traversal 初代维护线架构梳理

## 基线

- 原始标签：`v0.1.0`
- 封装维护版本：`0.1.1`
- Python：`>=3.9`
- 运行时依赖：仅 Python 标准库
- 原始模块逻辑：保持不变

## 七模块职责

| 步骤 | 模块 | 输入 | 输出 | 失败门禁 |
|---|---|---|---|---|
| 1 | `step01_file_discovery` | `DiscoveryConfig` | `DiscoveredFile[]` | 根目录或扩展名无效时异常 |
| 2 | `step02_environment_preflight` | `PreflightConfig` | `PreflightResult` | `PreflightGate` 阻止继续 |
| 3 | `step03_local_execution` | 预检、`ExecutionRequest`、验证器 | `ExecutionResult` | 未预检、请求无效、进程或验证失败 |
| 4 | `step04_wavefunction_export` | `WavefunctionExportRequest` | `WavefunctionExportResult` | 原计算失败或产物验证失败 |
| 5 | `step05_multiwfn_analysis` | `MultiwfnAnalysisRequest` | 日志、命令、JSON 摘要和结果 | 波函数、程序、进程或产物失败 |
| 6 | `step06_result_parsing` | `ResultParseRequest` | 结构化 JSON 与 `ResultParseResult` | 分析失败、解析或序列化失败 |
| 7 | `step07_vmd_visualization` | `VmdVisualizationRequest` | Tcl、场景、图片和结果 | VMD/Tachyon、脚本或产物失败 |

各模块通过不可变 dataclass 和枚举状态传递结果。后一步应检查前一步状态，而不是只检查
文件是否存在。

## 0.1.1 封装层

封装只新增以下边界：

```text
Python caller
  → chem_traversal.Traversal facade
  → original stepNN modules

CLI / wheel / pyz
  → chem_traversal.cli
  → Traversal facade
  → original stepNN modules
```

`Traversal` 是无状态门面，不改变请求、结果、状态枚举、执行器和验证器。统一 CLI 只封装
初代已有的日常入口：文件发现、环境预检、本地计算和 Multiwfn。其余模块继续通过
Python API 调用。

## 分发形式

- wheel：安装包和 `chem-traversal` 命令；
- sdist：包含源码、脚本、测试和双语手册；
- `.pyz`：标准库 zipapp，可在 Python 3.9+ 环境中直接运行；
- GitHub 标签源码：完整审查和开发版本。

`.pyz` 不是原生二进制，不包含 Python 解释器或外部科学软件。

## 基线验证

封装前，`v0.1.0` 的 36 项测试在 Python 3.9 与 Python 3.12 全部通过。封装新增测试覆盖：

- 顶层版本与 `Traversal` 导入；
- 七模块门面委托；
- CLI 版本输出；
- JSON 文件发现；
- 预检失败和日志；
- `--` 后外部参数转发与模拟成功执行。

## 保留的初代限制

- 没有批次计划、统一 dry-run、状态持久化或恢复；
- 没有 Slurm/PBS、并发和自动重试；
- 初代 VMD 模块可能修改 `.vmdrc`；
- 文件碰撞、日志覆盖和陈旧产物保护不等同于后续 Alpha 安全维护线；
- CLI 不替用户判断科学参数、成功标志或结果是否科学可信。

这些限制在用户手册中显式披露，不在 `0.1.1` 中大规模回写核心逻辑。
