# Traversal 0.1.1 Initial Packaged Edition User Guide

English | [简体中文](USER_GUIDE.zh-CN.md)

Applies to: `0.1.1`

Maintenance line: minimally packaged from the initial `v0.1.0` release

Edition identifier: `initial-packaged`

Traversal is a set of Python modules for computational-chemistry tasks. The initial packaged
edition does not rewrite the scientific logic of the seven original modules. It adds a stable
Python facade, unified command line, wheel/sdist packages, and a directly runnable `.pyz` program.

## 1. Release scope and capability boundaries

This release contains seven independent steps:

1. discover input files;
2. check local scientific software;
3. execute one local calculation;
4. export a text wavefunction;
5. run a Multiwfn analysis;
6. invoke a user-supplied result parser;
7. generate scenes and images through VMD/Tachyon.

The unified CLI packages the common file-discovery, environment-check, local-execution, and
Multiwfn operations. All seven modules are callable through the `Traversal` Python API or the
original `chem_traversal.modules` API.

This release is not a persistent web service or a cluster scheduler. It does not distribute ORCA,
Gaussian, CP2K, VASP, Multiwfn, VMD, Tachyon, or their licenses.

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
mkdir -p traversal-0.1.1
cd traversal-0.1.1
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install \
  https://github.com/lightzfpwings/Traversal/releases/download/v0.1.1/chem_traversal-0.1.1-py3-none-any.whl
chem-traversal --version
```

Expected output:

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

If PowerShell blocks activation scripts, invoke the environment directly:

```powershell
.\.venv\Scripts\python.exe -m pip install .\chem_traversal-0.1.1-py3-none-any.whl
.\.venv\Scripts\chem-traversal.exe --version
```

## 5. Run the `.pyz` without installation

Download the packaged program:

```bash
curl -LO \
  https://github.com/lightzfpwings/Traversal/releases/download/v0.1.1/chem-traversal-0.1.1.pyz
python3 chem-traversal-0.1.1.pyz --version
```

On Linux or macOS it can also run directly:

```bash
chmod +x chem-traversal-0.1.1.pyz
./chem-traversal-0.1.1.pyz --help
```

On Windows:

```powershell
py -3.9 .\chem-traversal-0.1.1.pyz --help
```

Every `chem-traversal` example below can be replaced with:

```bash
python3 chem-traversal-0.1.1.pyz
```

For example:

```bash
python3 chem-traversal-0.1.1.pyz discover /data/project --extension .inp
```

## 6. Source, editable, and offline installation

### 6.1 GitHub tag source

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
  ./chem_traversal-0.1.1-py3-none-any.whl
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

Results are stably sorted by relative path. Discovery is recursive and excludes hidden paths by
default. Options:

- `--no-recursive`: scan only the root;
- `--leaf-only`: accept inputs only in directories with no child directory;
- `--include-hidden`: explicitly include hidden paths;
- `--extension`: repeatable and case-sensitive.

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

By default, preflight checks only path and execution permission. ORCA and CP2K have known safe
version probes. Gaussian, VASP, and Multiwfn do not guess arguments that might start a calculation.
A failed preflight returns exit code `1` and writes the log; configuration errors return `2`.

### 8.2 Local calculation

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

### 8.3 Multiwfn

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

### 8.4 Legacy script compatibility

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
- `check_environment(config)`;
- `require_environment(results, log_path)`;
- `run_local(preflight, request, validator)`;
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
PreflightConfig → PreflightResult → PreflightGate
ExecutionRequest → ExecutionResult
WavefunctionExportRequest → WavefunctionExportResult
MultiwfnAnalysisRequest → MultiwfnAnalysisResult + JSON summary
ResultParseRequest → ResultParseResult + structured JSON
VmdVisualizationRequest → VmdVisualizationResult + scene/image
```

Each step accepts a structured request and returns a structured result. A failed result should make
the next module reject execution. The initial packaged edition provides a facade but does not build
a complete seven-step plan or decide whether scientific parameters are correct.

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

- the initial release has no unified dry-run, batch plan, JSON state persistence, or resume;
- `run-local` starts the real executable and has no second `--execute` confirmation;
- first runs must use copied inputs/results and explicit success markers;
- `--overwrite-output`, Multiwfn `--overwrite`, and `--cleanup delete` change files;
- the initial VMD module may synchronize or modify the user's `.vmdrc`; back it up or use an
  isolated user environment;
- path-collision, log-overwrite, and stale-artifact protection are weaker than the later Alpha
  safety release;
- Slurm/PBS, concurrency, automatic retries, resume, and complete seven-step orchestration are absent;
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
python3 dist/chem-traversal-0.1.1.pyz --version
```

Release validation should include:

- full tests on Python 3.9 and 3.12;
- wheel and sdist builds;
- isolated wheel installation;
- direct `.pyz` execution;
- CLI discovery, preflight rejection, and mock local success;
- confirmation that the sdist includes bilingual guides, scripts, and tests.

## 14. Upgrade, uninstall, and troubleshooting

Use different virtual environments for `v0.1.0`, `v0.1.1`, and the Alpha release. Uninstall:

```bash
python -m pip uninstall chem-traversal
deactivate
```

Deleting the `.pyz` removes only the packaged program. Uninstalling or removing a virtual
environment does not automatically delete calculation directories, but always verify full paths
before deleting anything.

Common problems:

- `ModuleNotFoundError`: activate the environment or set `PYTHONPATH=src` at the source root;
- missing `chem-traversal`: confirm the wheel is installed in the active environment and run
  `which chem-traversal`;
- `.pyz` is not directly executable: run `python3 chem-traversal-0.1.1.pyz`;
- `No matching distribution`: confirm Python is at least 3.9 and install the Release wheel directly;
- `not_found`: check the executable path, filename case, and execution permission;
- `validation_failed`: inspect output and validation markers, not only process exit code;
- output already exists: back it up before enabling an overwrite option;
- Multiwfn failure: check wavefunction format, command file, expected artifacts, and work directory;
- unexpected VMD behavior: inspect and back up `.vmdrc`, preferably in an isolated user environment.

See `ARCHITECTURE_INITIAL.md` at the project root for the architecture audit and
`INSTALL_LOCAL_SERVER.md` for Linux server deployment details.
