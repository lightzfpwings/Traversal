# Traversal 0.1.1 初代封装版用户手册

[English](USER_GUIDE.en.md) | 简体中文

适用版本：`0.1.1`

维护线：由初代 `v0.1.0` 最小封装而来

封装标识：`initial-packaged`

Traversal 是一组面向计算化学任务的 Python 模块。初代封装版不重写七个原始模块的
科学逻辑，而是在其上增加稳定的 Python 门面、统一命令行、wheel/sdist 包和可直接运行
的 `.pyz` 程序。

## 1. 版本定位与能力边界

本版本包含七个独立步骤：

1. 发现输入文件；
2. 检查本地科学软件；
3. 执行一个本地计算任务；
4. 导出文本波函数；
5. 运行 Multiwfn 分析；
6. 调用用户提供的结果解析器；
7. 通过 VMD/Tachyon 生成场景和图片。

统一 CLI 封装了日常最常用的文件发现、环境检查、本地执行和 Multiwfn 分析。全部七个
模块均可通过 `Traversal` Python API 或原有 `chem_traversal.modules` API 调用。

本版本不是常驻 Web 服务，也不是集群调度器。它不会分发 ORCA、Gaussian、CP2K、
VASP、Multiwfn、VMD、Tachyon 或相关许可证。

## 2. 系统要求

- Python 3.9 或更高版本；
- 推荐 Linux；macOS 可用于 Python 模块、打包和测试；
- Windows 可以安装 wheel 并运行纯 Python 功能，但真实科学软件链路未作为主要验收环境；
- `venv` 与 `pip`；
- 真实计算时，需要自行安装并获得对应专业软件许可；
- 从源码开发时可选安装 Git、`curl` 和 `tar`。

确认环境：

```bash
python3 --version
python3 -m pip --version
```

Traversal 运行时只使用 Python 标准库，没有第三方 Python 运行依赖。

## 3. 选择分发形式

| 分发形式 | 是否安装 | 是否包含 Python 解释器 | 适用场景 |
|---|---:|---:|---|
| wheel：`.whl` | 是 | 否 | 推荐的普通安装方式 |
| sdist：`.tar.gz` | 构建后安装 | 否 | 审查源码或需要源码构建 |
| zipapp：`.pyz` | 否 | 否 | 有 Python 3.9+、希望下载后直接运行 |
| GitHub 标签源码 | 可选 | 否 | 查看脚本、测试、文档或修改代码 |

`.pyz` 是完整封装的 Traversal Python 程序，但不是原生二进制文件；目标机器仍须安装
Python 3.9 或更高版本。所有分发形式都不包含外部科学软件。

## 4. wheel 安装

### 4.1 Linux 或 macOS

建议为每个 Traversal 版本创建独立虚拟环境：

```bash
mkdir -p traversal-0.1.1
cd traversal-0.1.1
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install \
  https://github.com/lightzfpwings/Traversal/releases/download/v0.1.1/chem_traversal-0.1.1-py3-none-any.whl
chem-traversal --version
```

预期输出：

```text
chem-traversal 0.1.1 (initial-packaged)
```

### 4.2 Windows PowerShell

```powershell
mkdir traversal-0.1.1
cd traversal-0.1.1
py -3.9 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install https://github.com/lightzfpwings/Traversal/releases/download/v0.1.1/chem_traversal-0.1.1-py3-none-any.whl
chem-traversal --version
```

如果 PowerShell 禁止激活脚本，可以不激活环境，直接调用：

```powershell
.\.venv\Scripts\python.exe -m pip install .\chem_traversal-0.1.1-py3-none-any.whl
.\.venv\Scripts\chem-traversal.exe --version
```

## 5. 无安装直接运行 `.pyz`

下载封装程序：

```bash
curl -LO \
  https://github.com/lightzfpwings/Traversal/releases/download/v0.1.1/chem-traversal-0.1.1.pyz
python3 chem-traversal-0.1.1.pyz --version
```

在 Linux 或 macOS 上也可以直接执行：

```bash
chmod +x chem-traversal-0.1.1.pyz
./chem-traversal-0.1.1.pyz --help
```

Windows 使用：

```powershell
py -3.9 .\chem-traversal-0.1.1.pyz --help
```

下文所有 `chem-traversal` 示例都可以替换为：

```bash
python3 chem-traversal-0.1.1.pyz
```

例如：

```bash
python3 chem-traversal-0.1.1.pyz discover /data/project --extension .inp
```

## 6. 源码、可编辑与离线安装

### 6.1 GitHub 标签源码

```bash
curl -L \
  https://github.com/lightzfpwings/Traversal/archive/refs/tags/v0.1.1.tar.gz \
  -o Traversal-v0.1.1-source.tar.gz
tar -xzf Traversal-v0.1.1-source.tar.gz
cd Traversal-0.1.1
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install -e .
chem-traversal --version
```

### 6.2 Git checkout

```bash
git clone https://github.com/lightzfpwings/Traversal.git
cd Traversal
git switch --detach v0.1.1
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install -e .
```

使用标签可以避免误用其他维护线的代码。

### 6.3 不安装直接从源码运行

```bash
PYTHONPATH=src python3 -m chem_traversal --version
PYTHONPATH=src python3 -m chem_traversal --help
```

### 6.4 离线服务器

在联网机器下载 wheel 或 `.pyz`，校验 Release 页面提供的 SHA-256，再复制到服务器。
wheel 离线安装：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --no-index --no-deps \
  ./chem_traversal-0.1.1-py3-none-any.whl
chem-traversal --version
```

如果服务器不能升级构建工具，使用 wheel 或 `.pyz`，不要在服务器上从 sdist 构建。

## 7. 首次验证与文件发现

查看版本和命令：

```bash
chem-traversal --version
chem-traversal --help
chem-traversal discover --help
```

文件发现不会启动任何外部程序，可以作为首次安全测试：

```bash
chem-traversal discover /data/project \
  --extension .inp \
  --extension .gjf
```

输出 JSON：

```bash
chem-traversal discover /data/project \
  --extension .inp \
  --json
```

发现结果按相对路径稳定排序。默认递归扫描并排除隐藏路径。可用参数：

- `--no-recursive`：只扫描根目录；
- `--leaf-only`：只处理不含子目录的叶子目录；
- `--include-hidden`：显式包含隐藏路径；
- `--extension`：可重复指定，扩展名区分大小写。

## 8. 统一 CLI 完整说明

### 8.1 环境预检

```bash
chem-traversal check-environment orca
chem-traversal check cp2k --executable /opt/cp2k/bin/cp2k.psmp
chem-traversal check orca \
  --executable /opt/orca/orca \
  --check-version \
  --log /data/project/logs/preflight.log
```

支持的软件标识：`orca`、`gaussian16`、`cp2k`、`vasp`、`multiwfn`。

默认只检查路径与执行权限。ORCA 和 CP2K 有安全版本探测参数；Gaussian、VASP 和
Multiwfn 默认不会因 `--check-version` 猜测可能启动计算的参数。预检失败返回退出码 `1`
并写入日志；配置错误返回 `2`。

### 8.2 本地计算

ORCA 示例：

```bash
chem-traversal run-local orca \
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
chem-traversal run-local cp2k \
  --executable /opt/cp2k/bin/cp2k.psmp \
  --workdir /data/project/cp2k-job \
  --input job.inp \
  --output job.out \
  --execution-log job.execution.log \
  --success-marker "PROGRAM ENDED AT" \
  -- -i job.inp
```

`--` 后的每个值作为独立参数直接传给科学软件，不经过 Shell，不支持管道、重定向、
命令替换或 `eval`。推荐始终提供 `--success-marker` 和已知 `--failure-marker`，不要只依赖
退出码。

失败现场策略：

- `--cleanup keep`：保留本次文件；
- `--cleanup quarantine`：默认，把本次新增的非保护文件移动到 `.failed_artifacts`；
- `--cleanup delete`：永久删除本次新增的非保护文件，使用前必须确认工作目录；
- `--overwrite-output`：显式允许覆盖已有主输出。

### 8.3 Multiwfn

命令文件每行保存一个 Multiwfn 菜单命令：

```bash
chem-traversal run-multiwfn \
  --wavefunction /data/water/water.wfx \
  --format wfx \
  --multiwfn /opt/Multiwfn/Multiwfn \
  --commands /data/water/commands/hirshfeld.in \
  --workdir /data/water/analysis/hirshfeld \
  --log multiwfn.log \
  --summary summary.json \
  --success-marker "Totally took up"
```

可用格式：`wfx`、`wfn`、`molden`、`fchk`、`mwfn`。`--expect-file` 可重复指定预期产物；
`--overwrite` 显式允许覆盖命令文件、日志、摘要和预期产物。

### 8.4 原有脚本兼容

完整源码仍保留：

```bash
PYTHONPATH=src python3 scripts/check_environment.py --help
PYTHONPATH=src python3 scripts/run_local_calculation.py --help
PYTHONPATH=src python3 scripts/run_multiwfn_analysis.py --help
```

wheel 和 `.pyz` 用户应优先使用统一 `chem-traversal` 命令。

## 9. Python API

顶层 `Traversal` 是七模块的无状态门面，直接返回原始模块结果，不隐藏状态和产物路径。

```python
from pathlib import Path

from chem_traversal import Traversal
from chem_traversal.modules import DiscoveryConfig, PreflightConfig

traversal = Traversal()

files = traversal.discover(
    DiscoveryConfig(
        root=Path("/data/project"),
        extensions=(".inp", ".gjf"),
    )
)

preflight = traversal.check_environment(
    PreflightConfig(
        software="orca",
        executable=Path("/opt/orca/orca"),
    )
)

traversal.require_environment(
    [preflight],
    Path("/data/project/logs/preflight.log"),
)
```

门面方法：

- `discover(config)`；
- `check_environment(config)`；
- `require_environment(results, log_path)`；
- `run_local(preflight, request, validator)`；
- `export_wavefunction(request)`；
- `analyze_multiwfn(request)`；
- `parse_result(request)`；
- `render_vmd(request)`。

`run_local` 要求调用者显式提供结果验证器。可以选择
`OutputMarkerValidator` 或仅用于受控测试的 `ExitCodeValidator`。

高级调用方仍可从 `chem_traversal.modules` 导入全部 51 个初代公开对象。

## 10. 七模块逻辑与产物

典型数据流：

```text
DiscoveryConfig → DiscoveredFile
PreflightConfig → PreflightResult → PreflightGate
ExecutionRequest → ExecutionResult
WavefunctionExportRequest → WavefunctionExportResult
MultiwfnAnalysisRequest → MultiwfnAnalysisResult + JSON summary
ResultParseRequest → ResultParseResult + structured JSON
VmdVisualizationRequest → VmdVisualizationResult + scene/image
```

每一步都接收结构化请求并返回结构化结果。前一步失败时，后续模块应通过结果状态拒绝
执行。初代封装版只提供门面，不自动替用户构造完整七步计划，也不自动判断科学参数是否
正确。

## 11. 外部科学软件配置

可以把程序加入 `PATH`：

```bash
export PATH=/opt/orca:$PATH
export PATH=/opt/cp2k/bin:$PATH
export PATH=/opt/Multiwfn:$PATH
```

也可以始终传绝对路径。服务器上推荐绝对路径，以便审计和复现。软件升级后应重新执行
预检，并在副本输入上确认成功/失败标志仍然适用。

Traversal 不验证许可证、不安装赝势或基组，也不替代各软件官方手册。MPI、线程数、
内存和临时目录由科学软件参数及服务器环境控制。

## 12. 数据安全与初代限制

在真实数据上运行前必须了解：

- 初代版本没有统一 dry-run、批次计划、JSON 状态持久化或断点恢复；
- `run-local` 会启动真实程序，没有 `--execute` 二次确认；
- 初次执行应使用输入和结果副本，并提供成功标志；
- `--overwrite-output`、Multiwfn `--overwrite` 和 `--cleanup delete` 都会改变文件；
- 初代 VMD 模块可能同步或修改用户 `.vmdrc`，使用前应备份或设置隔离的用户环境；
- 初代版本的路径碰撞、日志覆盖和陈旧产物保护弱于后续 Alpha 安全版；
- 没有 Slurm/PBS、并发、自动重试、断点恢复或完整七步编排；
- `.pyz` 只封装 Traversal Python 代码，不封装专业软件和 Python 解释器。

建议：每次任务使用独立工作目录；保留输入只读副本；备份输出和 `.vmdrc`；先做预检；
不要让输出、日志、命令、摘要和原始输入使用同一路径。

## 13. 测试与封装程序构建

源码测试：

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

编译检查：

```bash
PYTHONPYCACHEPREFIX=/tmp/traversal-pycache \
  PYTHONPATH=src python3 -m compileall -q src scripts tests
```

构建 `.pyz`：

```bash
python3 scripts/build_standalone.py
python3 dist/chem-traversal-0.1.1.pyz --version
```

本版本应完成以下发布验证：

- Python 3.9 与 3.12 全量测试；
- wheel、sdist 构建；
- wheel 隔离安装；
- `.pyz` 直接执行；
- CLI 文件发现、预检拒绝和模拟本地成功执行；
- sdist 包含双语手册、脚本和测试。

## 14. 升级、卸载与故障排查

建议 `v0.1.0`、`v0.1.1` 和 Alpha 版使用不同虚拟环境。卸载：

```bash
python -m pip uninstall chem-traversal
deactivate
```

删除 `.pyz` 只删除封装程序本身。卸载或删除虚拟环境不会自动删除计算目录，但执行任何
删除命令前仍应核实完整路径。

常见问题：

- `ModuleNotFoundError`：激活虚拟环境，或在源码根目录设置 `PYTHONPATH=src`；
- 找不到 `chem-traversal`：确认 wheel 安装在当前环境，运行 `which chem-traversal`；
- `.pyz` 无法直接执行：使用 `python3 chem-traversal-0.1.1.pyz`；
- `No matching distribution`：确认 Python 至少为 3.9，直接安装 Release wheel；
- `not_found`：检查软件路径、文件名、大小写和执行权限；
- `validation_failed`：检查输出、成功标志和失败标志，不要只看进程退出码；
- 输出已存在：先备份，确认后才使用覆盖参数；
- Multiwfn 失败：检查波函数格式、命令文件、预期产物和工作目录；
- VMD 行为异常：检查并备份 `.vmdrc`，优先在隔离用户环境测试。

架构梳理见项目根目录的 `ARCHITECTURE_INITIAL.md`，Linux 服务器部署细节见
`INSTALL_LOCAL_SERVER.md`。
