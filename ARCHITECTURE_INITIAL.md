# Traversal 初代维护线架构梳理

## 基线

- 原始标签：`v0.1.0`
- 当前兼容维护版本：`0.1.3`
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

## 0.1.2 任务准备与顺序编排层

`0.1.2` 保留上述边界，并新增一个只负责编排的 `chem_traversal.batch` 层：

```text
files/ or another input root
  → FileDiscovery
  → JobPreparer
  → jobs/<relative-parent>/<input-prefix>/<input-file>
  → batch-manifest.json

one preflight gate
  → SequentialBatchRunner
  → LocalCalculationRunner (one task at a time)
  → output marker validation
  → atomic batch-summary.json update after every task
```

批次层组合步骤 1–3 的发现、预检、执行和标志验证。可单独用 `prepare-jobs` 准备任务，
也可用 `run-batch` 完成预检、准备和顺序计算。

当前维护版的安全规则：

- 源输入保留原位，只向任务目录复制；
- 嵌套输入保留相对层级，且任务工作目录必须彼此独立；
- 复制前计算 SHA-256；相同目标可安全复用，内容不同时拒绝覆盖；
- `jobs` 与输入根目录必须相互独立，防止递归发现复制品；
- 已有输出通过标志验证且同任务执行日志记录成功退出时才跳过；
- `--rerun-failed` 会把旧任务现场移动到 `.previous/<timestamp>/` 后再运行；
- 批次清单和状态摘要通过同目录临时文件加 `os.replace` 原子更新。
- 发现阶段跳过符号链接。批次任务目录和输入、输出及执行日志路径拒绝符号链接。
- 清单/摘要必须留在 jobs 根目录内但不能进入任务目录；批次预检日志必须位于输入和
  jobs 根目录外；单任务输入、输出、执行日志和预检日志禁止路径别名。

ORCA 默认在空临时目录中探测版本。探测要求 `Program Version x.y...` 横幅和退出码
`0`，或者同一横幅、退出码 `2` 和 `Cannot open input file: --version` 错误同时出现。
实际计算环境仍通过带 `ORCA TERMINATED NORMALLY` 的小任务验证。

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

`0.1.2` 在此基础上增加目录映射、SHA-256 冲突、符号链接边界、顺序执行、逐任务摘要、
恢复跳过、失败阻塞/归档及 ORCA 6.1.1 版本探测回归测试。

## 维护线仍保留的限制

- 批次是单机顺序执行，不包含 Slurm/PBS 或并发资源调度；
- 没有自动重试；失败重跑必须由用户显式指定 `--rerun-failed`；
- `batch-summary.json` 是可恢复的任务摘要，不是事务型数据库，也不记录运行中进程 PID；
- `prepare-jobs` 是安全准备步骤；`run-batch` 没有第二个 `--execute` 确认；
- 初代 VMD 模块可能修改 `.vmdrc`；
- 文件碰撞、日志覆盖和陈旧产物保护不等同于后续 Alpha 安全维护线；
- CLI 不替用户判断科学参数、成功标志或结果是否科学可信。

这些限制在用户手册中显式披露。`0.1.3` 保留 `0.1.2` 的编排接口和七模块边界，继续沿初代维护线更新。
