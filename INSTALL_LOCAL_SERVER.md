# Traversal 本地服务器部署手册

本文档面向 Linux 本地服务器部署。当前 Traversal 是 Python 命令行工作流项目，
不是常驻 Web 服务；部署完成后通过脚本调用 ORCA、Gaussian16、CP2K、VASP、
Multiwfn、VMD 等本机软件。

适用封装版本：`0.1.3`。完整安装、CLI、Python API、安全限制和卸载说明见
[中文用户手册](docs/USER_GUIDE.zh-CN.md)；英文用户见
[English user guide](docs/USER_GUIDE.en.md)。

封装版优先级：

1. 有 Python 和 pip：安装 Release wheel；
2. 有 Python 但不希望安装：使用 Release `.pyz`；
3. 需要测试、脚本或开发：使用完整标签源码；
4. 离线服务器：在联网机器下载并校验 wheel 或 `.pyz` 后复制到服务器。

## 1. 服务器要求

- Linux 服务器或工作站。
- Python 3.9 或更高版本。
- 一个普通用户账号，不建议用 root 直接运行计算任务。
- 如需真实计算或后处理，需提前安装对应软件：
  - ORCA、Gaussian16、CP2K、VASP 用于计算。
  - Multiwfn 用于波函数后处理。
  - VMD/Tachyon 用于可视化渲染。

项目本身目前只使用 Python 标准库，不需要额外 Python 运行依赖。

## 2. 上传项目

示例目录：

```bash
mkdir -p /opt/traversal
cd /opt/traversal
```

如果服务器能访问代码仓库，可以在该目录拉取代码；如果不能访问仓库，可以从本机上传
整个项目目录到 `/opt/traversal`。最终目录中应能看到：

```text
pyproject.toml
README.md
src/
scripts/
tests/
```

## 3. 创建 Python 虚拟环境

```bash
cd /opt/traversal
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
```

如果服务器不能联网，先用源码路径方式运行：

```bash
export PYTHONPATH=/opt/traversal/src
```

该方式不需要安装 wheel，也不需要下载依赖。

## 4. 安装项目

从完整源码进行可编辑安装：

```bash
cd /opt/traversal
source .venv/bin/activate
python -m pip install -e .
chem-traversal --version
```

从 Release wheel 安装：

```bash
python -m pip install --no-deps ./chem_traversal-0.1.3-py3-none-any.whl
chem-traversal --version
```

如果当前虚拟环境已经部署 `0.1.1` 或 `0.1.2`，等待运行中的任务结束后直接原位升级：

```bash
source /path/to/existing/.venv/bin/activate  # Conda 用户可以改用 conda activate traversal
python -m pip install --upgrade --no-deps \
  ./chem_traversal-0.1.3-py3-none-any.whl
chem-traversal --version
```

联网环境也可以把本地 wheel 路径替换为 Release wheel URL。升级 Python 包不会移动或
删除现有输入、jobs、输出或专业软件；应等待当前 Traversal 命令结束后再升级。

不安装直接运行封装程序：

```bash
python3 chem-traversal-0.1.3.pyz --version
python3 chem-traversal-0.1.3.pyz --help
```

如果可编辑安装失败，通常是 pip/setuptools/wheel 版本过旧。先执行：

```bash
python -m pip install --upgrade pip setuptools wheel
```

然后重试安装。

服务器无法升级构建工具时，可以继续使用源码路径方式：

```bash
cd /opt/traversal
export PYTHONPATH=/opt/traversal/src
```

后续命令都在同一个终端会话里执行即可。

## 5. 配置外部软件路径

可以把外部软件加入 `PATH`，例如：

```bash
export PATH=/opt/orca:$PATH
export PATH=/opt/cp2k/bin:$PATH
export PATH=/opt/Multiwfn:$PATH
```

也可以每次运行时通过 `--executable` 或 `--multiwfn` 明确传入完整路径。建议在
服务器上用绝对路径，便于排查和复现。

## 6. 部署验证

先验证 Python 模块：

```bash
cd /opt/traversal
source .venv/bin/activate
python -m unittest discover -s tests -v
```

如果没有安装项目，则使用：

```bash
cd /opt/traversal
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

再验证外部软件是否可用：

```bash
PYTHONPATH=src python3 scripts/check_environment.py orca
PYTHONPATH=src python3 scripts/check_environment.py gaussian16
PYTHONPATH=src python3 scripts/check_environment.py cp2k
PYTHONPATH=src python3 scripts/check_environment.py vasp
PYTHONPATH=src python3 scripts/check_environment.py multiwfn
```

如果软件没有加入 `PATH`，使用完整路径：

```bash
PYTHONPATH=src python3 scripts/check_environment.py orca \
  --executable /opt/orca/orca --check-version
```

预检通过会显示“环境预检通过”。预检失败会显示失败原因，并写入
`logs/preflight.log`。

ORCA 6.1.1 会显示版本横幅后把 `--version` 当作输入文件并返回 2。默认探测使用空临时
目录，只有同时看到版本横幅和 `Cannot open input file: --version` 才接受退出码 2。
如果遇到 `version_check_failed`，可用 `chem-traversal --version` 核对安装版本，再查看
预检日志。运行小任务并检查输出中的 `ORCA TERMINATED NORMALLY` 可以验证计算环境。

## 7. 运行本地单任务计算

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

`--` 后面的参数会原样传给专业软件。不要把 Shell 管道、重定向或 `eval` 字符串
放在这里。

## 8. 准备并顺序运行批次

以用户 `/home/zfp_quantum` 的目录为例：

```text
/home/zfp_quantum/zfp/files/     # 原始 .inp，不移动
/home/zfp_quantum/zfp/jobs/      # 一任务一目录及输出
/home/zfp_quantum/zfp/logs/      # 预检日志
```

完成 ORCA 小任务测试后，先只准备目录并审核清单：

```bash
chem-traversal prepare-jobs /home/zfp_quantum/zfp/files \
  --jobs-root /home/zfp_quantum/zfp/jobs

python -m json.tool \
  /home/zfp_quantum/zfp/jobs/batch-manifest.json
```

确认任务数量和路径后顺序执行：

```bash
chem-traversal run-batch orca /home/zfp_quantum/zfp/files \
  --jobs-root /home/zfp_quantum/zfp/jobs \
  --executable /home/zfp_quantum/tools/orca_6_1_1_avx2/orca \
  --check-version \
  --preflight-log /home/zfp_quantum/zfp/logs/orca-preflight.log
```

默认每个 ORCA 任务使用输入文件名作为参数，以 `ORCA TERMINATED NORMALLY` 为成功
门禁，并在每个任务后更新 `jobs/batch-summary.json`。重复运行时，输出标志通过且日志
记录成功退出的任务会跳过。审核失败或日志缺失的现场后，可显式使用
`--rerun-failed` 将旧现场归档到 `.previous/<timestamp>/` 后重跑。

清单和摘要必须留在 jobs 根目录内但不能放入分子任务目录；批次预检日志应放在独立的
`/home/zfp_quantum/zfp/logs`，不能指向源输入或 jobs 中的文件。

该命令在当前机器上一次运行一个任务，不提供 Slurm/PBS、并发或自动重试。

## 9. 运行 Multiwfn 后处理

准备一个 Multiwfn 命令文件，例如 `/data/water/commands/hirshfeld.in`，每行一个
Multiwfn 菜单命令。然后运行：

```bash
PYTHONPATH=src python3 scripts/run_multiwfn_analysis.py \
  --wavefunction /data/water/water.wfx \
  --format wfx \
  --multiwfn /opt/Multiwfn/Multiwfn \
  --commands /data/water/commands/hirshfeld.in \
  --workdir /data/water/analysis/hirshfeld \
  --log multiwfn.log \
  --summary summary.json
```

## 10. 常见问题

### `ModuleNotFoundError: No module named 'chem_traversal'`

项目没有安装，或没有设置源码路径。解决方式二选一：

```bash
source .venv/bin/activate
python -m pip install -e .
```

或：

```bash
export PYTHONPATH=/opt/traversal/src
```

### `invalid command 'bdist_wheel'`

虚拟环境缺少 `wheel`。执行：

```bash
python -m pip install --upgrade pip setuptools wheel
```

### 预检显示 `not_found`

外部软件不在 `PATH` 中，或路径写错。用 `--executable` 指定完整路径，或更新
服务器用户的 `PATH`。

### 预检显示 `not_executable`

当前用户没有执行权限。请检查文件权限：

```bash
ls -l /path/to/executable
```

必要时由服务器管理员调整权限。

### `prepare-jobs` 拒绝覆盖

源输入与 jobs 中已复制输入的 SHA-256 不同。程序不会用新输入静默覆盖旧任务和结果。
建议使用新的 jobs 根目录建立新批次，或人工审核旧结果后再处理。

### 批次显示 `blocked_existing_output`

先检查任务输出的成功及失败标志，再确认执行日志是否存在并记录成功退出。确认需要
重跑时添加 `--rerun-failed`，旧现场会保留在 `.previous` 目录中。

## 11. 推荐目录结构

```text
/opt/traversal/              # Traversal 项目代码
/data/project-name/          # 计算输入、输出与日志
/data/project-name/logs/     # 预检日志、执行日志
/opt/orca/                   # ORCA
/opt/cp2k/                   # CP2K
/opt/Multiwfn/               # Multiwfn
```

计算数据建议放在 `/data`，不要写入项目代码目录，便于升级 Traversal 和清理任务数据。
