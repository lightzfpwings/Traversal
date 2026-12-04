# Traversal 0.1.3 quickstart: Run a batch of ORCA inputs on Linux

English | [简体中文](https://github.com/lightzfpwings/Traversal/blob/v0.1.3/docs/TUTORIAL.zh-CN.md)

Start with one water calculation, then use the same software to prepare and run `.inp` files
from `files/` in separate job directories. This tutorial assumes ORCA is installed and requires
no `sudo`. For other installation methods, options, and rollback, see the
[complete user guide](https://github.com/lightzfpwings/Traversal/blob/v0.1.3/docs/USER_GUIDE.en.md).

## 1. Install or upgrade

Activate the existing `traversal` Conda environment. On a new installation, run
`conda create -n traversal python=3.12 pip` first in a Conda-enabled shell.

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

Confirm that the wheel is marked `OK` and the version reports `0.1.3 (initial-packaged)`. For
an offline server, verify the wheel on a connected machine, copy the wheel and checksum file,
and recheck the wheel before installing.

## 2. Preflight and run one test job

Replace the project and ORCA paths with your own absolute paths. The project directory must
already exist.

```bash
project_root="$HOME/zfp"
orca_exe="$HOME/tools/orca_6_1_1_avx2/orca"
smoke_dir="$(mktemp -d "$project_root/smoke-v013.XXXXXX")"
chem-traversal check-environment orca --executable "$orca_exe" \
  --check-version --log "$smoke_dir/preflight.log"
```

Save the following as `water.inp` inside `$smoke_dir`:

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

Continue only after both commands succeed. This input checks the execution path. Choose the
method, basis set, charge, and spin multiplicity separately for production calculations.

## 3. Prepare and run a batch

Put the `.inp` files under `$project_root/files`. Choose a separate jobs directory such as
`jobs-v013`. `discover` lists inputs; `prepare-jobs` copies them and writes a manifest. Neither
command starts ORCA.

```bash
jobs_root="$project_root/jobs-v013"
mkdir -p "$project_root/logs"
chem-traversal discover "$project_root/files" --extension .inp --json
chem-traversal prepare-jobs "$project_root/files" --jobs-root "$jobs_root"
python -m json.tool "$jobs_root/batch-manifest.json"
```

Review the jobs and paths in the manifest. If inputs reference companions such as `xyzfile`
geometries or wavefunctions, copy them manually to the job directories at the referenced
relative paths. `prepare-jobs` copies only the selected inputs.

```bash
chem-traversal run-batch orca "$project_root/files" \
  --jobs-root "$jobs_root" --executable "$orca_exe" --check-version \
  --preflight-log "$project_root/logs/orca-v013.log" --stop-on-failure
python -m json.tool "$jobs_root/batch-summary.json"
```

`run-batch` executes jobs one at a time on this machine. When rerunning the same command, a job
is skipped only when its output markers and execution log both confirm success. If a job reports
`blocked_existing_output`, review its output and log first. Use `--rerun-failed` only when you
intend to recompute it; the old attempt is archived first.
