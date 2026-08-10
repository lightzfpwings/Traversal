# Traversal 用户手册

[English](USER_GUIDE.en.md) | 简体中文

适用版本：`0.2.0a2.dev0`

架构版本：`prototype-1`

状态 Schema：`prototype-state-1`

Traversal 是一个面向计算化学任务的模块化 Python 工作流雏形。当前统一入口可以完成
输入发现、任务规划、软件预检、默认演练、可选本地顺序执行和 JSON 状态记录。旧模块
继续提供波函数导出、Multiwfn 分析、结果解析和 VMD/Tachyon 渲染能力，但这些步骤尚未
全部接入统一编排器。

> 当前版本是 Alpha 开发快照，不是生产调度系统。并发、断点续跑、自动重试、
> Slurm/PBS、专用软件适配器和真实 LLM 客户端尚未实现。

## 1. 系统要求

- Python 3.9 或更高版本；
- Linux、macOS，或其他能够运行标准 Python 子进程的系统；
- 真实计算时，需要单独安装并取得相应软件许可；
- 当前识别的软件名称：`orca`、`gaussian16`、`cp2k`、`vasp`、`multiwfn`。

Traversal 本身只使用 Python 标准库。ORCA、Gaussian、CP2K、VASP、Multiwfn、VMD
和 Tachyon 不随本项目分发。

## 2. 安装

### 2.1 可编辑安装

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install -e .
chem-traversal --version
```

预期版本输出：

```text
chem-traversal 0.2.0a2.dev0 (prototype-1)
```

### 2.2 不安装直接运行

```bash
PYTHONPATH=src python3 -m chem_traversal --version
```

服务器部署细节见 [本地服务器部署手册](../INSTALL_LOCAL_SERVER.md)。

## 3. 统一命令行

当前统一命令为：

```bash
chem-traversal prototype [选项]
```

未安装时使用：

```bash
PYTHONPATH=src python3 -m chem_traversal prototype [选项]
```

### 3.1 必需参数

| 参数 | 含义 |
|---|---|
| `--root PATH` | 输入文件扫描根目录 |
| `--extension EXT` | 输入扩展名，可以重复提供 |
| `--software NAME` | 软件名称：`orca`、`gaussian16`、`cp2k`、`vasp` 或 `multiwfn` |

### 3.2 发现与规划参数

| 参数 | 默认值 | 含义 |
|---|---:|---|
| `--executable PATH` | 从 `PATH` 搜索 | 明确指定可执行文件 |
| `--state-file PATH` | `<root>/.traversal/prototype-state.json` | 状态文件位置 |
| `--no-recursive` | 关闭 | 只扫描根目录 |
| `--leaf-only` | 关闭 | 只处理叶子目录中的输入 |
| `--include-hidden` | 关闭 | 包含隐藏文件和隐藏目录 |
| `--software-arg VALUE` | `{input_name}` | 单个软件参数，可以重复提供 |
| `--output-suffix TEXT` | `.out` | 输出文件后缀 |
| `--log-suffix TEXT` | `.execution.log` | 执行日志后缀 |

软件参数支持以下占位符：

- `{input_name}`：输入文件名；
- `{input_path}`：输入绝对路径；
- `{prefix}`：去掉最后一个扩展名的文件名；
- `{workdir}`：任务工作目录；
- `{relative_path}`：相对扫描根目录的路径。

参数值以 `-` 开头时使用等号形式，例如 `--software-arg=-i`。

### 3.3 执行与验证参数

| 参数 | 含义 |
|---|---|
| `--execute` | 启动真实本地顺序执行；省略时只演练 |
| `--success-marker TEXT` | 输出中必须出现的成功标志，可以重复提供 |
| `--failure-marker TEXT` | 输出中不能出现的失败标志，可以重复提供 |
| `--allow-exit-code-only` | 明确允许只按退出码判断成功 |
| `--timeout SECONDS` | 单个任务超时 |
| `--cleanup keep\|quarantine\|delete` | 失败现场处理策略 |
| `--overwrite-output` | 允许覆盖已有计算输出 |
| `--overwrite-log` | 允许覆盖已有执行日志 |
| `--stop-on-failure` | 首个失败后跳过剩余任务 |

使用 `--execute` 时，必须至少提供一个成功标志，或显式使用
`--allow-exit-code-only`。对真实科学计算，推荐使用软件的正常结束标志，不要只依赖退出码。

## 4. 运行模式

### 4.1 默认演练

```bash
chem-traversal prototype \
  --root /data/project \
  --extension .inp \
  --software orca \
  --executable /opt/orca/orca
```

演练会发现文件、生成任务计划、检查软件并写入状态，但不会启动计算程序。

### 4.2 顺序执行

```bash
chem-traversal prototype \
  --root /data/project \
  --extension .inp \
  --software orca \
  --executable /opt/orca/orca \
  --execute \
  --software-arg '{input_name}' \
  --success-marker 'ORCA TERMINATED NORMALLY'
```

任务按相对路径稳定排序并逐个执行。当前没有并发执行。

### 4.3 CP2K 参数示例

```bash
chem-traversal prototype \
  --root /data/cp2k-project \
  --extension .inp \
  --software cp2k \
  --executable /opt/cp2k/bin/cp2k.psmp \
  --execute \
  --software-arg=-i \
  --software-arg '{input_name}' \
  --success-marker 'PROGRAM ENDED AT'
```

## 5. 状态与退出码

状态文件包含软件版本、Schema、计划 ID、根目录、任务参数、输入/输出/日志位置、
任务状态、退出码、耗时和汇总。每个任务开始、结束或被跳过后都会立即原子保存快照。

工作流状态包括：

- `planned`：演练完成，任务尚未执行；
- `preflight_failed`：软件预检失败；
- `running`：执行中；
- `completed`：全部任务成功，或没有匹配输入；
- `partial_failure`：部分任务成功，部分失败或跳过；
- `failed`：没有任务成功。

CLI 退出码：

- `0`：演练成功或全部执行成功；
- `1`：预检失败、执行失败或部分失败；
- `2`：配置或安全门禁拒绝。

## 6. 文件安全规则

- 状态文件不能与输入、输出、日志或软件可执行文件共用路径；
- 已有状态文件必须包含兼容的 Traversal Schema，否则拒绝覆盖；
- 输出和日志后缀不能包含 `/`、`\\` 或父目录路径；
- 同一批次的输入、输出和日志必须使用互不冲突的路径；
- 执行产物必须位于任务工作目录内；
- 输出和日志分别需要显式覆盖许可；
- 覆盖模式会先删除旧的预期产物，再验证软件是否重新生成；
- VMD 启动命令注入本次 Tcl 脚本，不修改用户的 `.vmdrc`。

建议始终保留输入文件的独立备份，并先使用默认演练检查计划。

## 7. 失败现场处理

- `keep`：保留本次运行产生的所有文件；
- `quarantine`：默认选项，把本次新增且未受保护的顶层条目移动到
  `.failed_artifacts`；
- `delete`：永久删除本次新增且未受保护的条目，必须由用户显式选择。

输入、主输出、执行日志、显式保护路径和运行前已有文件不会被清理器删除。

## 8. 兼容脚本

统一 CLI 尚未编排所有旧模块，因此保留三个脚本：

```bash
PYTHONPATH=src python3 scripts/check_environment.py --help
PYTHONPATH=src python3 scripts/run_local_calculation.py --help
PYTHONPATH=src python3 scripts/run_multiwfn_analysis.py --help
```

- `check_environment.py`：单独检查软件环境；
- `run_local_calculation.py`：执行一个已预检的本地计算；
- `run_multiwfn_analysis.py`：把审核后的命令文件传给 Multiwfn。

## 9. 测试与诊断

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m chem_traversal prototype --help
```

常见问题：

- `ModuleNotFoundError`：安装项目或设置 `PYTHONPATH=src`；
- `not_found`：检查 `PATH`，或使用 `--executable`；
- `not_executable`：检查文件权限；
- “日志/输出已经存在”：确认旧文件后，分别使用对应覆盖参数；
- “任务产物路径冲突”：调整扩展名组合、后缀或目录结构；
- “状态 Schema 不兼容”：保留旧状态文件，选择新的状态路径，不要直接覆盖。

## 10. 当前不支持的能力

- SQLite 状态恢复和断点续跑；
- 自动重试、错误修复与资源升级；
- 并发、Slurm 和 PBS；
- ORCA/Gaussian/CP2K/VASP 专用计算适配器；
- 从计算到后处理、结果、图表和报告的完整统一编排；
- 真实 LLM 服务调用。

逐步上手示例见 [中文教程](TUTORIAL.zh-CN.md)。架构边界见
[架构雏形说明](../ARCHITECTURE_PROTOTYPE.md)。
