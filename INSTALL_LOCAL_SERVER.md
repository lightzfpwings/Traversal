# Traversal 本地服务器部署手册

适用软件版本：`0.2.0a2.dev1`；架构版本：`prototype-1`。

本文档面向 Linux 本地服务器部署。当前 Traversal 是 Python 命令行工作流项目，
不是常驻 Web 服务；部署完成后通过脚本调用 ORCA、Gaussian16、CP2K、VASP、
Multiwfn、VMD 等本机软件。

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

推荐安装方式：

```bash
cd /opt/traversal
source .venv/bin/activate
python -m pip install -e .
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

### 单文件 `.pyz` 方式

如果不希望安装 Traversal，可以在开发机或服务器源码目录构建单文件版本：

```bash
cd /opt/traversal
PYTHONPATH=src python3 scripts/build_standalone.py \
  --output /opt/traversal/chem-traversal-0.2.0a2.dev1.pyz
python3 /opt/traversal/chem-traversal-0.2.0a2.dev1.pyz --version
```

也可以只把构建好的 `.pyz` 上传到服务器。它不需要 `pip install`，但仍要求 Python
3.9+，也不会包含 ORCA、CP2K、Multiwfn 等外部软件和许可证。后续示例中的
`chem-traversal` 可以替换为：

```bash
python3 /opt/traversal/chem-traversal-0.2.0a2.dev1.pyz
```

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

先确认实际部署版本。安装版、源码版和 `.pyz` 三种方式任选其一：

```bash
PYTHONPATH=src python3 -m chem_traversal --version
python3 /opt/traversal/chem-traversal-0.2.0a2.dev1.pyz --version
```

预期输出包含 `chem-traversal 0.2.0a2.dev1 (prototype-1)`。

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

## 7. 运行本地计算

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

## 8. 运行 Multiwfn 后处理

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

## 9. 常见问题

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

## 10. 推荐目录结构

```text
/opt/traversal/              # Traversal 项目代码
/data/project-name/          # 计算输入、输出与日志
/data/project-name/logs/     # 预检日志、执行日志
/opt/orca/                   # ORCA
/opt/cp2k/                   # CP2K
/opt/Multiwfn/               # Multiwfn
```

计算数据建议放在 `/data`，不要写入项目代码目录，便于升级 Traversal 和清理任务数据。
