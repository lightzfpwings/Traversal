# Traversal 0.1.3 Initial Maintenance Edition User Guide

English | [简体中文](https://github.com/lightzfpwings/Traversal/blob/v0.1.3/docs/USER_GUIDE.zh-CN.md)

Applies to: `0.1.3`

Maintenance line: minimally packaged from the initial `v0.1.0` release

Edition identifier: `initial-packaged`

Traversal is a set of Python modules for computational-chemistry tasks. Version `0.1.3` retains
the `0.1.2` local sequential batch workflow and the seven initial modules. It tightens checks for
task paths, reuse of existing results, and ORCA 6.1.1 version probing.
For a first deployment, start with the [quickstart](https://github.com/lightzfpwings/Traversal/blob/v0.1.3/docs/TUTORIAL.en.md).

## 1. Release scope and capability boundaries

This release contains seven independent steps:

1. discover input files;
2. check local scientific software;
3. execute one local calculation;
4. export a text wavefunction;
5. run a Multiwfn analysis;
6. invoke a user-supplied result parser;
7. generate scenes and images through VMD/Tachyon.

The unified CLI packages discovery, job preparation, environment checks, one-task execution,
sequential batches, and Multiwfn operations. All seven modules remain callable through the
`Traversal` Python API or the original `chem_traversal.modules` API.

This release is not a persistent web service or a cluster scheduler. `run-batch` executes jobs
sequentially on one machine; it does not schedule Slurm/PBS jobs or concurrent resources. It does
not distribute ORCA, Gaussian, CP2K, VASP, Multiwfn, VMD, Tachyon, or their licenses.

## 2. System requirements

- Python 3.9 or later;
- Linux recommended; macOS is suitable for the Python modules, packaging, and tests;
- Windows can install the wheel and run pure-Python functions, but real scientific-program chains
  are not a primary acceptance environment;
- `venv` and `pip`;
- separately installed and appropriately licensed scientific software for real calculations;
- optional Git, `curl`, and `tar` for source development.

Check the environment:

```bash
python3 --version
python3 -m pip --version
```

Traversal uses only the Python standard library at runtime and has no third-party Python runtime
dependencies.

## 3. Choose a distribution format

| Format | Installation | Bundles Python | Intended use |
|---|---:|---:|---|
| wheel: `.whl` | Yes | No | Recommended normal installation |
| sdist: `.tar.gz` | Build then install | No | Source review or source builds |
| zipapp: `.pyz` | No | No | Download-and-run where Python 3.9+ exists |
| GitHub tag source | Optional | No | Scripts, tests, documentation, or modification |

The `.pyz` is a fully packaged Traversal Python program, not a native binary. The target machine
still needs Python 3.9 or later. No distribution format includes external scientific software.

## 4. Install the wheel

### 4.1 Linux or macOS

Use a separate virtual environment for each Traversal release:

```bash
mkdir -p traversal-0.1.3
cd traversal-0.1.3
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install \
  https://github.com/lightzfpwings/Traversal/releases/download/v0.1.3/chem_traversal-0.1.3-py3-none-any.whl
chem-traversal --version
```

Expected output:

```text
chem-traversal 0.1.3 (initial-packaged)
```

### 4.2 Windows PowerShell

```powershell
mkdir traversal-0.1.3
cd traversal-0.1.3
py -3.9 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install https://github.com/lightzfpwings/Traversal/releases/download/v0.1.3/chem_traversal-0.1.3-py3-none-any.whl
chem-traversal --version
```

If PowerShell blocks activation scripts, invoke the environment directly:

```powershell
.\.venv\Scripts\python.exe -m pip install .\chem_traversal-0.1.3-py3-none-any.whl
.\.venv\Scripts\chem-traversal.exe --version
```

## 5. Run the `.pyz` without installation

Download the packaged program:

```bash
curl -LO \
  https://github.com/lightzfpwings/Traversal/releases/download/v0.1.3/chem-traversal-0.1.3.pyz
python3 chem-traversal-0.1.3.pyz --version
```

On Linux or macOS it can also run directly:

```bash
chmod +x chem-traversal-0.1.3.pyz
./chem-traversal-0.1.3.pyz --help
```

On Windows:

```powershell
py -3.9 .\chem-traversal-0.1.3.pyz --help
```

Every `chem-traversal` example below can be replaced with:

```bash
python3 chem-traversal-0.1.3.pyz
```

For example:

```bash
python3 chem-traversal-0.1.3.pyz discover /data/project --extension .inp
```

## 6. Source, editable, and offline installation

### 6.1 GitHub tag source

```bash
curl -L \
  https://github.com/lightzfpwings/Traversal/archive/refs/tags/v0.1.3.tar.gz \
  -o Traversal-v0.1.3-source.tar.gz
tar -xzf Traversal-v0.1.3-source.tar.gz
cd Traversal-0.1.3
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
git switch --detach v0.1.3
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install -e .
```

Using the tag avoids accidentally using code from another maintenance line.

### 6.3 Run directly from source

```bash
PYTHONPATH=src python3 -m chem_traversal --version
PYTHONPATH=src python3 -m chem_traversal --help
```

### 6.4 Offline server

Download the wheel or `.pyz` on an internet-connected computer, verify the SHA-256 published on the
Release page, and copy the file to the server. Install the wheel offline:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --no-index --no-deps \
  ./chem_traversal-0.1.3-py3-none-any.whl
chem-traversal --version
```

If the server cannot update build tools, use the wheel or `.pyz` instead of building from the sdist.

## 7. First verification and file discovery

Inspect the version and commands:

```bash
chem-traversal --version
chem-traversal --help
chem-traversal discover --help
```

File discovery never starts external software, so it is a safe first test:

```bash
chem-traversal discover /data/project \
  --extension .inp \
  --extension .gjf
```

Emit JSON:

```bash
chem-traversal discover /data/project \
  --extension .inp \
  --json
```

Results are sorted by relative path. Discovery skips symbolic links. By default, it scans
recursively and excludes hidden paths.

- `--no-recursive`: scan only the root;
- `--leaf-only`: accept inputs only in directories with no child directory;
- `--include-hidden`: explicitly include hidden paths;
- `--extension`: repeatable and case-sensitive.

`discover` only lists files. It does not copy them, create job directories, or start scientific
software. After one real smoke calculation has passed, use `prepare-jobs` or `run-batch` below.

## 8. Complete unified CLI reference

### 8.1 Environment preflight

```bash
chem-traversal check-environment orca
chem-traversal check cp2k --executable /opt/cp2k/bin/cp2k.psmp
chem-traversal check orca \
  --executable /opt/orca/orca \
  --check-version \
  --log /data/project/logs/preflight.log
```

Supported identifiers: `orca`, `gaussian16`, `cp2k`, `vasp`, and `multiwfn`.

By default, preflight checks only path and execution permission. CP2K uses a normally terminating
version command. Traversal probes ORCA from an empty temporary directory. ORCA 6.1.1 prints a
`Program Version 6.1.1` banner and treats `--version` as an input filename. Traversal accepts its
exit code 2 only when the banner and `Cannot open input file: --version` both appear. For Gaussian,
VASP, and Multiwfn, use the path and permission check.

A version probe confirms identity and version, not calculation readiness. Before a batch, a small
real input must still produce `ORCA TERMINATED NORMALLY`. Failed preflight returns `1` and writes
the log; configuration errors return `2`.

### 8.2 Prepare one directory per job

Suppose the immutable source inputs are:

```text
/home/zfp_quantum/zfp/files/
├── water.inp
├── methane.inp
└── group/ethanol.inp
```

Run:

```bash
chem-traversal prepare-jobs /home/zfp_quantum/zfp/files \
  --jobs-root /home/zfp_quantum/zfp/jobs
```

The result is:

```text
/home/zfp_quantum/zfp/jobs/
├── water/water.inp
├── methane/methane.inp
├── group/ethanol/ethanol.inp
└── batch-manifest.json
```

Rules:

- `.inp` is discovered recursively by default; repeat `--extension` or use `--no-recursive`;
- source files remain in place and copied metadata is retained;
- nested relative paths are preserved to prevent same-name inputs from colliding;
- task directories must be independent. Rename or reorganize inputs such as `water.inp` and
  `water/variant.inp` that would produce nested task directories;
- SHA-256 is recorded for every input; an identical prepared input is safely reused;
- if the source changed while an old jobs copy exists, the command refuses to overwrite it;
- the input and jobs roots must be separate and non-nested;
- the default manifest is `jobs/batch-manifest.json`; `--manifest` must still remain inside the jobs
  root and outside every task directory.

Use this command to review the count, paths, and hashes before a batch. Prepare any companion
files required by `xyzfile`, external wavefunction references, or other relative paths in the
corresponding job directory. `prepare-jobs` copies only inputs with the selected extensions.

### 8.3 Sequential batch calculation

The following command performs one preflight, prepares inputs using the `prepare-jobs` rules,
and runs ORCA jobs sequentially in manifest order.

```bash
chem-traversal run-batch orca /home/zfp_quantum/zfp/files \
  --jobs-root /home/zfp_quantum/zfp/jobs \
  --executable /home/zfp_quantum/tools/orca_6_1_1_avx2/orca \
  --check-version \
  --preflight-log /home/zfp_quantum/zfp/logs/orca-preflight.log
```

ORCA defaults:

- each job runs `orca {input_name}`;
- success marker: `ORCA TERMINATED NORMALLY`;
- failure marker: `ORCA finished by error termination`;
- failed-run cleanup policy: `quarantine`;
- summary: `jobs/batch-summary.json`;
- the summary stays inside the jobs root but outside task directories, while the batch preflight
  log must stay outside both the input and jobs roots;
- the summary is atomically updated after each job, so interruption cannot leave half-written JSON.

Use `--success-marker`, `--failure-marker`, `--timeout`, and `--cleanup` to adjust rules. CP2K uses
`-i {input_name}` and `PROGRAM ENDED AT` by default. Custom arguments go after `--` and may use:

- `{input_name}`: input filename inside the job directory;
- `{input_path}`: absolute input path;
- `{task_id}`: relative task identifier;
- `{work_directory}`: task work directory.

Resume and failure rules:

- a task becomes `skipped_success` when its output passes the current markers and its execution log
  records a successful exit from the same program;
- an incomplete or unvalidated output/log pair is preserved as `blocked_existing_output`;
- explicit `--rerun-failed` moves the old job artifacts except its input to
  `.previous/<timestamp>/` before rerunning;
- `--stop-on-failure` stops on a failed or blocked task and leaves remaining tasks `pending`;
- exit code `0` requires every task to be `success` or `skipped_success`; otherwise it is `1`.

`run-batch` is a local sequential runner: it never starts multiple ORCA processes concurrently and
does not provide automatic retry, Slurm/PBS submission, resource queues, or cross-node scheduling.

### 8.4 One local calculation

ORCA example:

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

CP2K example:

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

Each value after `--` is passed as a separate argument to the scientific executable without a
shell. Pipes, redirection, command substitution, and `eval` are unsupported. Always provide a
`--success-marker` and known `--failure-marker` where possible instead of relying only on exit code.

Failed-run policies:

- `--cleanup keep`: retain files from this run;
- `--cleanup quarantine`: default; move new unprotected files to `.failed_artifacts`;
- `--cleanup delete`: permanently delete new unprotected files; confirm the work directory first;
- `--overwrite-output`: explicitly allow replacement of the main output.

Input, output, execution log, and preflight log must use distinct paths. The CLI rejects aliases
before preflight or process startup so log archival/writes cannot damage an input or output.

### 8.5 Multiwfn

Store one Multiwfn menu command per line in a command file:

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

Formats: `wfx`, `wfn`, `molden`, `fchk`, and `mwfn`. Repeat `--expect-file` for expected artifacts.
`--overwrite` explicitly allows replacement of command, log, summary, and expected output files.

### 8.6 Legacy script compatibility

The full source retains:

```bash
PYTHONPATH=src python3 scripts/check_environment.py --help
PYTHONPATH=src python3 scripts/run_local_calculation.py --help
PYTHONPATH=src python3 scripts/run_multiwfn_analysis.py --help
```

Wheel and `.pyz` users should prefer the unified `chem-traversal` command.

## 9. Python API

The top-level `Traversal` class is a stateless facade over the seven modules. It returns original
module results without hiding status or artifact paths.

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

Facade methods:

- `discover(config)`;
- `prepare_jobs(config)`;
- `check_environment(config)`;
- `require_environment(results, log_path)`;
- `run_local(preflight, request, validator)`;
- `run_batch(preflight, preparation, config)`;
- `export_wavefunction(request)`;
- `analyze_multiwfn(request)`;
- `parse_result(request)`;
- `render_vmd(request)`.

`run_local` requires an explicit result validator. Use `OutputMarkerValidator`, or use
`ExitCodeValidator` only for controlled tests.

Advanced callers can still import all 51 initial public objects from `chem_traversal.modules`.

## 10. Seven-module logic and artifacts

Typical data flow:

```text
DiscoveryConfig → DiscoveredFile
JobPreparationConfig → PreparedJob[] + batch-manifest.json
PreflightConfig → PreflightResult → PreflightGate
ExecutionRequest → ExecutionResult
PreparedJob[] + PreflightResult → BatchExecutionResult + batch-summary.json
WavefunctionExportRequest → WavefunctionExportResult
MultiwfnAnalysisRequest → MultiwfnAnalysisResult + JSON summary
ResultParseRequest → ResultParseResult + structured JSON
VmdVisualizationRequest → VmdVisualizationResult + scene/image
```

Each step accepts a structured request and returns a structured result. A failed result should make
the next module reject execution. The batch layer composes discovery, preflight, and step 3 local
execution only. It does not automatically run steps 4–7 or decide whether scientific parameters
are correct.

## 11. Configure external scientific software

Add applications to `PATH`:

```bash
export PATH=/opt/orca:$PATH
export PATH=/opt/cp2k/bin:$PATH
export PATH=/opt/Multiwfn:$PATH
```

Absolute paths are also supported and are recommended on servers for auditability and
reproducibility. After upgrading scientific software, rerun preflight and confirm validation markers
on copied inputs.

Traversal does not validate licenses, install pseudopotentials or basis sets, or replace official
software documentation. MPI, threads, memory, and temporary directories are controlled by the
scientific program and server environment.

## 12. Data safety and initial-release limitations

Understand these points before using real data:

- `prepare-jobs` is a safe preparation command, but `run-batch` starts real programs immediately;
- batches are sequential, with atomic JSON summaries and successful-task skipping, but no
  process-level checkpoint database;
- Slurm/PBS, concurrent resource scheduling, and automatic retry are absent;
- `run-local` starts the real executable and has no second `--execute` confirmation;
- first runs must use copied inputs/results and explicit success markers;
- `--overwrite-output`, Multiwfn `--overwrite`, and `--cleanup delete` change files;
- the initial VMD module may synchronize or modify the user's `.vmdrc`; back it up or use an
  isolated user environment;
- the batch covers discovery, preflight, and calculation, not complete seven-step orchestration;
- `.pyz` packages Traversal Python code only, not scientific software or the Python interpreter.

Use a separate work directory per task, retain read-only input copies, back up outputs and `.vmdrc`,
run preflight first, and never reuse one path for input, output, log, commands, or summary.

## 13. Tests and packaged-program build

Run source tests:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Compile check:

```bash
PYTHONPYCACHEPREFIX=/tmp/traversal-pycache \
  PYTHONPATH=src python3 -m compileall -q src scripts tests
```

Build the `.pyz`:

```bash
python3 scripts/build_standalone.py
python3 dist/chem-traversal-0.1.3.pyz --version
```

Release validation should include:

- full tests on Python 3.9 and 3.12;
- wheel and sdist builds;
- isolated wheel installation;
- direct `.pyz` execution;
- CLI discovery, preflight rejection, and mock local success;
- confirmation that the sdist includes bilingual guides, scripts, and tests.

## 14. In-place upgrade, rollback, uninstall, and troubleshooting

### 14.1 Upgrade an installed 0.1.1 or 0.1.2 wheel in place

Do not uninstall first. Wait for current Traversal commands to finish, activate the existing
environment, and let pip replace the installed package in place:

```bash
conda activate traversal
python -m pip install --upgrade \
  https://github.com/lightzfpwings/Traversal/releases/download/v0.1.3/chem_traversal-0.1.3-py3-none-any.whl
chem-traversal --version
python -m pip show chem-traversal
```

The expected version is `0.1.3`. This replaces only Python package files; it does not modify
`/home/zfp_quantum/zfp/files`, jobs, calculation outputs, ORCA, or Multiwfn.

On an offline server, copy the new wheel to the server and run:

```bash
python -m pip install --upgrade --no-index --no-deps \
  ./chem_traversal-0.1.3-py3-none-any.whl
```

### 14.2 Upgrade an editable source install

Confirm that the checkout has no uncommitted changes, select the new tag, and refresh the editable
install in the same environment:

```bash
cd /path/to/Traversal
git status --short
git fetch --tags
git switch --detach v0.1.3
python -m pip install --upgrade -e .
chem-traversal --version
```

### 14.3 Upgrade a `.pyz`

A `.pyz` is not a pip installation. Keep the new file beside the old one, validate it, and point
run scripts to the new file:

```bash
python3 chem-traversal-0.1.3.pyz --version
python3 chem-traversal-0.1.3.pyz prepare-jobs --help
```

Keep `chem-traversal-0.1.2.pyz` temporarily as a rollback executable.

### 14.4 Roll back without uninstalling

To return to `0.1.2`, install its wheel directly into the same environment:

```bash
python -m pip install \
  https://github.com/lightzfpwings/Traversal/releases/download/v0.1.2/chem_traversal-0.1.2-py3-none-any.whl
chem-traversal --version
```

Program rollback does not reverse jobs or calculation results already created. Version `0.1.2`
still supports sequential batches, but does not require a successful execution-log record when
resuming. Review existing results before resuming in a previously used jobs directory.

### 14.5 Uninstall

Only uninstall when Traversal is no longer needed:

```bash
python -m pip uninstall chem-traversal
deactivate
```

Deleting a `.pyz` removes only that packaged program. Removing the package or environment does not
automatically delete calculation directories.

Common problems:

- `ModuleNotFoundError`: activate the environment or set `PYTHONPATH=src` at the source root;
- missing `chem-traversal`: confirm the wheel is installed in the active environment and run
  `which chem-traversal`;
- `.pyz` is not directly executable: run `python3 chem-traversal-0.1.3.pyz`;
- `No matching distribution`: confirm Python is at least 3.9 and install the Release wheel directly;
- `not_found`: check the executable path, filename case, and execution permission;
- ORCA `version_check_failed`: check `chem-traversal --version` and read the preflight log.
  Only the known ORCA `--version` exit-code and output combination is treated as valid;
- `prepare-jobs` reports a refused overwrite: source and prepared SHA-256 values differ; create a
  new jobs batch or review the old results before making a manual decision;
- for `blocked_existing_output`, review the output and execution log. Use `--rerun-failed` to archive
  the previous attempt and rerun after reviewing it;
- `validation_failed`: inspect output and validation markers, not only process exit code;
- Multiwfn failure: check wavefunction format, command file, expected artifacts, and work directory;
- unexpected VMD behavior: inspect and back up `.vmdrc`, preferably in an isolated user environment.

See `ARCHITECTURE_INITIAL.md` at the project root for the architecture audit and
`INSTALL_LOCAL_SERVER.md` for Linux server deployment details.
