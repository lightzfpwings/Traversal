# Traversal 0.1.3 上手教程：Linux 上运行一批 ORCA 输入

简体中文 | [English](https://github.com/lightzfpwings/Traversal/blob/v0.1.3/docs/TUTORIAL.en.md)

这个示例从一个水分子小任务开始，再演示如何把 `files/` 下的 `.inp` 输入整理到 `jobs/`。
假设 ORCA 已由普通用户安装。示例不使用 `sudo`。其他安装方式、配置选项和回滚步骤见
[完整用户手册](https://github.com/lightzfpwings/Traversal/blob/v0.1.3/docs/USER_GUIDE.zh-CN.md)。

## 1. 安装或升级

已有 `traversal` Conda 环境时直接激活；第一次使用则先在已初始化 Conda 的 shell 中
执行 `conda create -n traversal python=3.12 pip`。

```bash
conda activate traversal
download_dir="$(mktemp -d)"
cd "$download_dir"
release_url=https://github.com/lightzfpwings/Traversal/releases/download/v0.1.3
curl -fLO "$release_url/chem_traversal-0.1.3-py3-none-any.whl"
curl -fLO "$release_url/SHA256SUMS.txt"
sha256sum --ignore-missing --check SHA256SUMS.txt &&
  python -m pip install --upgrade --no-deps ./chem_traversal-0.1.3-py3-none-any.whl
chem-traversal --version
python -m pip check
```

确认 SHA-256 显示 wheel 为 `OK`，且版本显示 `0.1.3 (initial-packaged)`。离线服务器可在联网
机器校验文件后，把 wheel 和校验文件一起传到服务器，再校验并安装。

## 2. 预检与单任务试跑

把示例中的项目和 ORCA 路径替换为你的绝对路径。项目目录应已经存在。

```bash
project_root="$HOME/zfp"
orca_exe="$HOME/tools/orca_6_1_1_avx2/orca"
smoke_dir="$(mktemp -d "$project_root/smoke-v013.XXXXXX")"
chem-traversal check-environment orca --executable "$orca_exe" \
  --check-version --log "$smoke_dir/preflight.log"
```

在 `$smoke_dir` 内保存以下内容为 `water.inp`：

```text
! HF STO-3G
* xyz 0 1
O  0.000000  0.000000  0.000000
H  0.758000  0.000000  0.504000
H -0.758000  0.000000  0.504000
*
```

```bash
chem-traversal run-local orca --executable "$orca_exe" \
  --workdir "$smoke_dir" --input water.inp --output water.out \
  --execution-log water.execution.log \
  --success-marker "ORCA TERMINATED NORMALLY" -- water.inp
grep -F "ORCA TERMINATED NORMALLY" "$smoke_dir/water.out"
```

两条命令均成功后再运行批次。这个输入只用于确认执行链路，正式计算需要单独选择方法、
基组、电荷和自旋多重度。

## 3. 准备并运行批次

把待算 `.inp` 文件放在 `$project_root/files`。选择一个独立的任务目录，例如 `jobs-v013`。
`discover` 只列出输入，`prepare-jobs` 复制输入并写清单；这两步都不会运行 ORCA。

```bash
jobs_root="$project_root/jobs-v013"
mkdir -p "$project_root/logs"
chem-traversal discover "$project_root/files" --extension .inp --json
chem-traversal prepare-jobs "$project_root/files" --jobs-root "$jobs_root"
python -m json.tool "$jobs_root/batch-manifest.json"
```

确认清单中的任务和路径正确。若输入引用 `xyzfile` 或外部波函数等配套文件，按其相对
路径手动复制到对应任务目录。`prepare-jobs` 只复制选中的输入文件。

```bash
chem-traversal run-batch orca "$project_root/files" \
  --jobs-root "$jobs_root" --executable "$orca_exe" --check-version \
  --preflight-log "$project_root/logs/orca-v013.log" --stop-on-failure
python -m json.tool "$jobs_root/batch-summary.json"
```

`run-batch` 会在本机逐个执行任务。再次运行相同命令时，只有输出标志和执行日志均证明
成功的任务才会跳过。遇到 `blocked_existing_output` 时先查看输出和日志，确认需要重算后
再使用 `--rerun-failed`。该选项会先归档旧现场。
