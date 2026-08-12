# Traversal 入门教程

[English](TUTORIAL.en.md) | 简体中文

本教程使用一个本地模拟程序演示 `0.2.0a2.dev1` 的完整统一链路，不需要安装 ORCA、
CP2K 或其他专业软件。完成后，你可以把模拟程序替换成真实软件路径。

## 1. 准备环境

在 Traversal 仓库根目录执行：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install -e .
chem-traversal --version
```

也可以不安装，并在后续命令前保留 `PYTHONPATH=src python3 -m chem_traversal`。

还可以构建与初代封装方式一致的单文件版本：

```bash
PYTHONPATH=src python3 scripts/build_standalone.py \
  --output /tmp/chem-traversal-0.2.0a2.dev1.pyz
python3 /tmp/chem-traversal-0.2.0a2.dev1.pyz --version
```

使用 `.pyz` 完成本教程时，把后续所有 `chem-traversal` 替换为
`python3 /tmp/chem-traversal-0.2.0a2.dev1.pyz`。它无需安装 Traversal，但仍需 Python 3.9+。

## 2. 创建教程输入和模拟程序

```bash
mkdir -p tutorial_demo/jobs
printf '! HF STO-3G\n* xyz 0 1\nO 0 0 0\n*\n' \
  > tutorial_demo/jobs/water.inp
printf '#!/bin/sh\nprintf "input=%%s\\n" "$1"\nprintf "ORCA TERMINATED NORMALLY\\n"\n' \
  > tutorial_demo/fake_orca
chmod +x tutorial_demo/fake_orca
```

目录应为：

```text
tutorial_demo/
├── fake_orca
└── jobs/
    └── water.inp
```

模拟程序只输出接收到的文件名和一个正常结束标志，不执行科学计算。

## 3. 先做演练

```bash
chem-traversal prototype \
  --root tutorial_demo/jobs \
  --extension .inp \
  --software orca \
  --executable tutorial_demo/fake_orca
```

预期关键信息：

```text
工作流状态：planned
任务数：1
```

此时不会生成 `water.out`。状态写入：

```text
tutorial_demo/jobs/.traversal/prototype-state.json
```

查看状态：

```bash
python3 -m json.tool \
  tutorial_demo/jobs/.traversal/prototype-state.json
```

确认以下字段：

- `package_version` 为 `0.2.0a2.dev1`；
- `workflow_status` 为 `planned`；
- `tasks[0].input_file` 指向 `water.inp`；
- `tasks[0].output_file` 指向 `water.out`；
- `tasks[0].status` 为 `planned`。

## 4. 显式执行

```bash
chem-traversal prototype \
  --root tutorial_demo/jobs \
  --extension .inp \
  --software orca \
  --executable tutorial_demo/fake_orca \
  --execute \
  --software-arg '{input_name}' \
  --success-marker 'ORCA TERMINATED NORMALLY'
```

预期结果：

```text
工作流状态：completed
任务数：1
```

生成文件：

```text
tutorial_demo/jobs/water.out
tutorial_demo/jobs/water.execution.log
tutorial_demo/jobs/.traversal/prototype-state.json
```

检查科学输出和执行日志：

```bash
sed -n '1,40p' tutorial_demo/jobs/water.out
sed -n '1,80p' tutorial_demo/jobs/water.execution.log
```

`water.out` 应包含 `ORCA TERMINATED NORMALLY`，状态 JSON 的汇总应为一个成功任务。

## 5. 观察覆盖保护

不加覆盖选项重复执行上一条命令。工作流应拒绝覆盖已有输出或日志，并以退出码 `1`
结束。确认旧文件确实可以替换后，才使用：

```bash
chem-traversal prototype \
  --root tutorial_demo/jobs \
  --extension .inp \
  --software orca \
  --executable tutorial_demo/fake_orca \
  --execute \
  --software-arg '{input_name}' \
  --success-marker 'ORCA TERMINATED NORMALLY' \
  --overwrite-output \
  --overwrite-log
```

输出和日志使用独立许可，避免只想替换一个文件时误伤另一个文件。

## 6. 演示失败与停止策略

创建一个失败程序和三个输入：

```bash
printf 'input\n' > tutorial_demo/jobs/a_good.inp
printf 'input\n' > tutorial_demo/jobs/b_bad.inp
printf 'input\n' > tutorial_demo/jobs/c_after.inp
printf '#!/bin/sh\ncase "$1" in\n  *bad*) echo FAILED; exit 7 ;;\n  *) echo OK; exit 0 ;;\nesac\n' \
  > tutorial_demo/fake_batch
chmod +x tutorial_demo/fake_batch
```

为避免与前面的 `water` 产物冲突，先把本次输出放到新的目录：

```bash
mkdir -p tutorial_demo/batch
cp tutorial_demo/jobs/a_good.inp tutorial_demo/batch/
cp tutorial_demo/jobs/b_bad.inp tutorial_demo/batch/
cp tutorial_demo/jobs/c_after.inp tutorial_demo/batch/
```

运行：

```bash
chem-traversal prototype \
  --root tutorial_demo/batch \
  --extension .inp \
  --software orca \
  --executable tutorial_demo/fake_batch \
  --execute \
  --software-arg '{input_name}' \
  --success-marker OK \
  --stop-on-failure
```

预期状态是 `partial_failure`：`a_good` 成功，`b_bad` 失败，`c_after` 被跳过。
CLI 返回 `1`，状态 JSON 会分别记录 `success`、`failed` 和 `skipped`。

## 7. 替换为真实 ORCA

在确认真实 ORCA 路径和输入文件后，把 `--executable` 换成实际路径：

```bash
chem-traversal prototype \
  --root /data/project \
  --extension .inp \
  --software orca \
  --executable /opt/orca/orca \
  --execute \
  --software-arg '{input_name}' \
  --success-marker 'ORCA TERMINATED NORMALLY' \
  --failure-marker 'ORCA finished by error termination'
```

真实运行前建议：

1. 先去掉 `--execute` 做演练；
2. 确认每个输入的输出和日志路径；
3. 为原始输入和历史输出保留独立备份；
4. 根据软件版本核对成功与失败标志；
5. 不要在生产数据上使用未经检查的 `--allow-exit-code-only` 或 `delete` 清理策略。

## 8. 下一步

- 完整参数和安全规则：[中文用户手册](USER_GUIDE.zh-CN.md)；
- Linux 部署：[本地服务器部署手册](../INSTALL_LOCAL_SERVER.md)；
- 架构边界：[架构雏形说明](../ARCHITECTURE_PROTOTYPE.md)；
- 版本记录：[CHANGELOG](../CHANGELOG.md)。
