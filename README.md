# Chem Traversal

面向计算化学批量任务的模块化工作流项目。Python 负责文件发现、结构化状态、
结果处理，并通过不启用 Shell 的受控子进程调用本地科学软件。

> 当前分支是初代维护线 `0.1.3`。本版保留七个核心模块与单机顺序批次入口，收紧 ORCA
> 版本探测、任务路径和断点恢复检查，并精简旧脚本和构建产物。

## 用户手册

| Language | User guide | Tutorial |
|---|---|---|
| 简体中文 | [完整用户手册](docs/USER_GUIDE.zh-CN.md) | [Linux 与 ORCA 批处理上手](docs/TUTORIAL.zh-CN.md) |
| English | [Complete user guide](docs/USER_GUIDE.en.md) | [Linux and ORCA batch quickstart](docs/TUTORIAL.en.md) |

架构和封装边界见 [初代维护线架构梳理](ARCHITECTURE_INITIAL.md)。

## 封装版快速开始

安装 wheel 后可以直接调用：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install \
  https://github.com/lightzfpwings/Traversal/releases/download/v0.1.3/chem_traversal-0.1.3-py3-none-any.whl
chem-traversal --version
chem-traversal --help
```

已安装 `0.1.1` 或 `0.1.2` 时直接在原环境升级：

```bash
source /path/to/existing/.venv/bin/activate
python -m pip install --upgrade \
  https://github.com/lightzfpwings/Traversal/releases/download/v0.1.3/chem_traversal-0.1.3-py3-none-any.whl
chem-traversal --version
```

不安装直接运行：

```bash
python3 chem-traversal-0.1.3.pyz --version
python3 chem-traversal-0.1.3.pyz discover /data/project --extension .inp
```

Python 直接调用：

```python
from chem_traversal import Traversal

traversal = Traversal()
```

`.pyz`、wheel 和 sdist 只封装 Traversal Python 代码，不包含 Python 解释器、科学软件
或许可证。

## 当前模块

模块文件名使用 Python 可直接导入的 `stepNN_` 前缀表达流水线顺序。没有使用
`01_xxx.py` 这类数字开头的文件名，因为它不能作为普通 Python 模块标识符
出现在 `import` 语句中。

当前顺序如下：

1. `step01_file_discovery.py`：发现输入文件。
2. `step02_environment_preflight.py`：检查本地软件环境。
3. `step03_local_execution.py`：执行本地计算任务。
4. `step04_wavefunction_export.py`：导出文本波函数。
5. `step05_multiwfn_analysis.py`：运行 Multiwfn 后处理。
6. `step06_result_parsing.py`：调用用户或 LLM 提供的结果解析器。
7. `step07_vmd_visualization.py`：通过 VMD 导出 Tachyon 场景并可选渲染图片。

`FileDiscovery` 负责发现指定扩展名的输入文件。它不会调用 ORCA、Gaussian、
CP2K、VASP 或任何 Shell 命令，因此可以独立测试和迭代。

```python
from pathlib import Path

from chem_traversal.modules import DiscoveryConfig, FileDiscovery

config = DiscoveryConfig(
    root=Path("/data/calculations"),
    extensions=(".inp", ".gjf"),
    recursive=True,
    leaf_directories_only=False,
)

for item in FileDiscovery().discover(config):
    print(item.relative_path, item.prefix)
```

`LocalEnvironmentPreflight` 负责在提交任务前检查本地计算软件。默认只检查
程序路径和 Linux 执行权限，不会启动正式计算。

```python
from chem_traversal.modules import LocalEnvironmentPreflight, PreflightConfig

result = LocalEnvironmentPreflight().check(
    PreflightConfig(software="orca", check_version=True)
)

if not result.ready:
    raise RuntimeError(result.message)
```

## Linux 环境

项目要求 Python 3.9 或更高版本。当前运行代码只使用 Python 标准库，
不需要安装额外的第三方运行时依赖。

在项目根目录创建虚拟环境并安装：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install -e .
chem-traversal --version
```

如果服务器不能联网或构建工具版本受限，也可以不安装项目，改用
`PYTHONPATH=src` 直接运行脚本和测试。完整本地服务器部署步骤见
`INSTALL_LOCAL_SERVER.md`。

运行测试：

```bash
python -m unittest discover -s tests -v
```

也可以在尚未安装项目时直接测试：

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## 软件环境预检

在项目根目录运行以下命令。程序会自动从 Linux 的 `PATH` 中搜索软件：

```bash
PYTHONPATH=src python3 scripts/check_environment.py orca
PYTHONPATH=src python3 scripts/check_environment.py gaussian16
PYTHONPATH=src python3 scripts/check_environment.py cp2k
PYTHONPATH=src python3 scripts/check_environment.py vasp
PYTHONPATH=src python3 scripts/check_environment.py multiwfn
```

预检命令默认使用 `logs/preflight.log` 记录错误，也可以指定其他位置：

```bash
PYTHONPATH=src python3 scripts/check_environment.py orca \
  --log /data/project/logs/preflight.log
```

门禁规则如下：

1. 任意预检项目失败时，错误会同时显示在终端并写入 `.log` 文件。
2. 命令以退出码 `1` 终止，后续工作流模块不得执行。
3. 下一次预检全部通过时，原错误日志改名为 `.log.back`。
4. 如果已经存在更早的 `.log.back`，会由最近一次已解决的错误报告替换。
5. 没有历史错误时，预检通过不会创建空日志。

也可以明确指定程序路径：

```bash
PYTHONPATH=src python3 scripts/check_environment.py orca \
  --executable /opt/orca/orca --check-version
```

CP2K 使用正常退出的版本命令。ORCA 的默认版本探测在空临时目录运行。遇到退出码
`2` 时，只有同时出现 `Program Version` 横幅和 `Cannot open input file: --version`
才确认版本。Gaussian16 和 VASP 默认检查路径与权限。实际计算环境请用小任务验证。

预检状态包括：

- `ready`：找到程序且检查通过。
- `not_found`：指定路径和 `PATH` 中均未找到程序。
- `not_executable`：文件存在，但当前 Linux 用户没有执行权限。
- `version_check_failed`：版本探测超时、退出异常或没有安全的探测参数。

## 本地计算执行

执行模块只接受已经通过预检的软件路径。用户通过 `--` 后面的参数列表控制
不同软件的调用方式，不接受 Shell 管道、重定向或 `eval` 字符串；主输出重定向
由执行模块统一处理。

ORCA 示例：

```bash
PYTHONPATH=src python3 scripts/run_local_calculation.py orca \
  --executable /opt/orca/orca \
  --workdir /data/project/water \
  --input water.inp \
  --output water.out \
  --execution-log water.execution.log \
  --success-marker "ORCA TERMINATED NORMALLY" \
  -- water.inp
```

CP2K 示例：

```bash
PYTHONPATH=src python3 scripts/run_local_calculation.py cp2k \
  --executable /opt/cp2k/bin/cp2k.psmp \
  --workdir /data/project/cp2k-job \
  --input job.inp \
  --output job.out \
  --execution-log job.execution.log \
  --success-marker "PROGRAM ENDED AT" \
  -- -i job.inp
```

执行结果包括：

- `success`：进程退出码和输出标志均通过，可以进入后处理模块。
- `preflight_rejected`：软件没有通过环境预检，未启动进程。
- `invalid_request`：输入、工作目录或覆盖策略不合法。
- `start_failed`：无法创建进程或输出文件。
- `timeout`：运行超过用户设置的时间限制。
- `process_failed`：专业软件返回非零退出码。
- `validation_failed`：进程退出码为零，但输出内容没有通过验证。

失败文件策略通过 `--cleanup` 设置：

- `keep`：保留全部现场文件。
- `quarantine`：默认策略，把本次新增的非保护文件移动到 `.failed_artifacts`。
- `delete`：永久删除本次新增的非保护文件，必须由用户明确指定。

无论采用哪种策略，原始输入、主输出、执行日志、用户保护文件以及运行前已有
文件都不会被清理。执行模块仅处理本次运行新增的顶层文件或目录。

## 任务目录准备与顺序批次

将平铺或嵌套的 `.inp` 文件复制为一任务一目录，同时保留原始输入：

```bash
chem-traversal prepare-jobs /data/project/files \
  --jobs-root /data/project/jobs
```

随后顺序运行整个 ORCA 批次：

```bash
chem-traversal run-batch orca /data/project/files \
  --jobs-root /data/project/jobs \
  --executable /opt/orca/orca \
  --preflight-log /data/project/logs/orca-preflight.log
```

ORCA 批次默认使用 `{input_name}` 参数、`ORCA TERMINATED NORMALLY` 成功标志和
已知错误终止标志。准备清单写入 `jobs/batch-manifest.json`，每个任务结束后原子更新
`jobs/batch-summary.json`。再次执行时，只有输出标志通过且执行日志记录成功退出的任务才
会跳过。单独留下的输出或日志也会阻止覆盖。审核现场后可用 `--rerun-failed` 归档到
`.previous/<timestamp>/` 并重跑。

清单和摘要须位于 jobs 根目录内且独立于各任务目录。批次预检日志须位于输入和 jobs 根
目录外。单任务 CLI 会检查输入、输出、执行日志与预检日志及其备份是否冲突。

该批次执行器是单机顺序运行器，不是 Slurm/PBS 或并发资源调度器。

## 兼容性约束

- 使用 `pathlib` 处理路径，不写死 Windows 或 macOS 路径格式。
- 不依赖 VS Code；VS Code 只作为本地开发工具。
- Linux 文件名区分大小写，扩展名匹配也保持大小写敏感。
- 后续外部命令统一通过受控的执行模块调用，不在业务模块中使用 `eval`。

## 文本波函数与 Multiwfn 后处理

计算执行成功后，可以使用 `WavefunctionExporter` 调用软件配套转换工具，
生成 WFX、WFN、Molden、FCHK 或 MWFN 文本波函数。导出模块直接接收
`ExecutionResult`；原计算失败时不会启动转换程序。

ORCA 的标准请求可以通过 `OrcaWavefunctionExportFactory` 构造：

```python
request = OrcaWavefunctionExportFactory.molden(
    calculation_result=calculation_result,
    gbw_file=Path("water.gbw"),
    output_file=Path("water.molden"),
    orca_2mkl=Path("/opt/orca/orca_2mkl"),
)
export_result = WavefunctionExporter().export(request)
```

Multiwfn 模块不判断用户应该执行哪种波函数分析，只把外部提供的命令序列
原样传递给 Multiwfn。每次分析都会保存命令文件、原始终端输出和 JSON 摘要；
导出失败不会改变原计算状态，也不会启动 Multiwfn。

```bash
PYTHONPATH=src python3 scripts/run_multiwfn_analysis.py \
  --wavefunction /data/water.wfx \
  --format wfx \
  --multiwfn /opt/Multiwfn/Multiwfn \
  --commands commands/hirshfeld.in \
  --workdir /data/water/analysis/hirshfeld \
  --log multiwfn.log
```

Python 调用方当前可以使用 `UserCommandProvider` 提供用户命令。模块同时定义
了 `MultiwfnCommandProvider` 接口；后续 LLM 只需实现该接口，把用户需求转换
为 `MultiwfnCommands`，不需要修改 Multiwfn 进程执行代码。Multiwfn 菜单编号
可能随版本变化，因此生成命令的一方仍应负责版本适配和命令审核。

## 结果解析接口

不同计算任务会生成不同格式的后处理结果，因此核心项目只提供通用解析接口，
不把某一种 Multiwfn 输出格式写死在框架里。用户自定义解析器或后续 LLM
解析器只需要实现 `AnalysisResultParser`，把 `MultiwfnAnalysisResult` 中的
输出文件转换为 JSON 可序列化的数据。

```python
from chem_traversal.modules import ParsedResult, ResultParserRunner


class ChargeCsvParser:
    def parse(self, context):
        source = context.output_files[0]
        rows = source.read_text(encoding="utf-8").splitlines()[1:]
        charges = []
        for row in rows:
            atom, charge = row.split(",")
            charges.append({"atom": int(atom), "charge": float(charge)})
        return ParsedResult(data={"charges": charges})


parse_result = ResultParserRunner().parse(request)
```

解析模块会在上游 Multiwfn 分析失败时拒绝运行，并在成功后写出标准 JSON。
后续图片、图表或报告模块应优先消费这个标准化解析结果，而不是直接读取
Multiwfn 原始终端日志。

## VMD 与 Tachyon 可视化

`VmdTachyonRenderer` 负责把结构文件交给 VMD，导出 Tachyon 可读取的场景文本，
并在系统存在 Tachyon 时继续渲染图片。模块的执行顺序如下：

1. 检查 VMD 是否存在；找不到 VMD 时直接停止。
2. 检查 `~/.vmdrc` 或调用方指定的 `.vmdrc`，内容与预设不一致时先覆盖更新。
3. 生成 VMD Tcl 脚本，并使用 `vmd -dispdev text -e render.vmd` 执行。
4. 校验 VMD 是否生成 Tachyon 场景文件。
5. 检查 Tachyon 是否存在；不存在时返回 `scene_exported`，保留场景文件并停止。
6. 存在 Tachyon 时调用渲染器输出图片。

默认脚本提供器是 `BasicVmdScriptProvider`，用于快速生成基础结构图。高级用户
或后续 LLM 参数层可以实现 `VmdScriptProvider`，但核心执行器始终使用参数列表
调用外部程序，不拼接 Shell 命令字符串。
