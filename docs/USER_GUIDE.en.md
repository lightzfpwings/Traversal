# Traversal User Guide

English | [简体中文](USER_GUIDE.zh-CN.md)

Applies to: `0.2.0a2.dev1`

Architecture: `prototype-1`

State schema: `prototype-state-1`

Traversal is a modular Python workflow prototype for computational chemistry tasks. The unified
entry point currently supports input discovery, task planning, software preflight, dry runs,
optional sequential local execution, and JSON state recording. Legacy modules continue to provide
wavefunction export, Multiwfn analysis, result parsing, and VMD/Tachyon rendering, but those stages
are not yet fully connected to the unified orchestrator.

> This release is an alpha development snapshot, not a production scheduler. Concurrency,
> resume, automatic retries, Slurm/PBS, dedicated calculator adapters, and real LLM clients are
> not implemented yet.

## 1. Requirements

- Python 3.9 or later;
- Linux, macOS, or another platform capable of running standard Python subprocesses;
- separately installed and appropriately licensed scientific software for real calculations;
- recognized software names: `orca`, `gaussian16`, `cp2k`, `vasp`, and `multiwfn`.

Traversal itself uses only the Python standard library. ORCA, Gaussian, CP2K, VASP, Multiwfn,
VMD, and Tachyon are not distributed with this project.

## 2. Installation

### 2.1 Install the wheel

After downloading the wheel from the Release, install it in an isolated environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install ./chem_traversal-0.2.0a2.dev1-py3-none-any.whl
chem-traversal --version
```

Expected version output:

```text
chem-traversal 0.2.0a2.dev1 (prototype-1)
```

The wheel installs both the `chem-traversal` command and the importable `chem_traversal` package.

### 2.2 Single-file `.pyz`

Following the initial release's packaging strategy, build a single-file application with the
Python standard library:

```bash
PYTHONPATH=src python3 scripts/build_standalone.py \
  --output dist/chem-traversal-0.2.0a2.dev1.pyz
python3 dist/chem-traversal-0.2.0a2.dev1.pyz --version
```

Copy the resulting `.pyz` to another machine and run it without installing Traversal:

```bash
python3 chem-traversal-0.2.0a2.dev1.pyz prototype --help
```

The target still needs Python 3.9 or later. The archive does not contain ORCA, Gaussian, CP2K,
VASP, Multiwfn, VMD, Tachyon, or licenses. In later examples, replace `chem-traversal` with
`python3 /absolute/path/chem-traversal-0.2.0a2.dev1.pyz` when using this form.

### 2.3 Editable installation

For development or source modifications:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install -e .
chem-traversal --version
```

### 2.4 Run directly from source

```bash
PYTHONPATH=src python3 -m chem_traversal --version
```

For Linux server deployment details, see the
[local server deployment guide](../INSTALL_LOCAL_SERVER.md), currently maintained in Chinese.

## 3. Direct Python calls

The top-level `Traversal` facade owns no hidden mutable state. Its `run` method calls the current
unified workflow. `execute=False` makes this example a dry run:

```python
from pathlib import Path

from chem_traversal import PrototypeWorkflowConfig, Traversal

result = Traversal().run(
    PrototypeWorkflowConfig(
        root=Path("/data/project"),
        extensions=(".inp",),
        software="orca",
        executable=Path("/opt/orca/orca"),
        execute=False,
    )
)

print(result.snapshot.status.value)
print(result.state_file)
```

The facade also exposes `discover`, `check_environment`, `require_environment`, `run_local`,
`export_wavefunction`, `analyze_multiwfn`, `parse_result`, and `render_vmd`, returning the original
tested result contracts. Scientific parameters, success criteria, and overwrite permissions remain
explicit caller responsibilities.

## 4. Unified CLI

The installed command is:

```bash
chem-traversal prototype [options]
```

Without installation, use:

```bash
PYTHONPATH=src python3 -m chem_traversal prototype [options]
```

The packaged CLI also provides:

| Subcommand | Purpose |
|---|---|
| `prototype` | Discover, plan, preflight, dry-run or execute sequentially, and save state |
| `discover` | Discover inputs only, with optional JSON output |
| `check-environment` | Run software preflight independently |
| `run-local` | Run one local task with an explicit result-validation policy |
| `run-multiwfn` | Run reviewed Multiwfn commands on an existing text wavefunction |

### 4.1 Required options

| Option | Meaning |
|---|---|
| `--root PATH` | Root directory to scan for inputs |
| `--extension EXT` | Input extension; may be repeated |
| `--software NAME` | `orca`, `gaussian16`, `cp2k`, `vasp`, or `multiwfn` |

### 4.2 Discovery and planning options

| Option | Default | Meaning |
|---|---:|---|
| `--executable PATH` | Search `PATH` | Explicit executable path |
| `--state-file PATH` | `<root>/.traversal/prototype-state.json` | State file location |
| `--no-recursive` | Off | Scan only the root directory |
| `--leaf-only` | Off | Process inputs only in leaf directories |
| `--include-hidden` | Off | Include hidden files and directories |
| `--software-arg VALUE` | `{input_name}` | One software argument; may be repeated |
| `--output-suffix TEXT` | `.out` | Output filename suffix |
| `--log-suffix TEXT` | `.execution.log` | Execution-log suffix |

Software arguments support these placeholders:

- `{input_name}`: input filename;
- `{input_path}`: absolute input path;
- `{prefix}`: filename without its final extension;
- `{workdir}`: task working directory;
- `{relative_path}`: path relative to the scan root.

Use the equals form for values beginning with `-`, for example `--software-arg=-i`.

### 4.3 Execution and validation options

| Option | Meaning |
|---|---|
| `--execute` | Start real sequential local execution; omission means dry run |
| `--success-marker TEXT` | Text that must appear in output; may be repeated |
| `--failure-marker TEXT` | Text that must not appear in output; may be repeated |
| `--allow-exit-code-only` | Explicitly allow exit-code-only success validation |
| `--timeout SECONDS` | Per-task timeout |
| `--cleanup keep\|quarantine\|delete` | Failed-run artifact policy |
| `--overwrite-output` | Permit replacing an existing calculation output |
| `--overwrite-log` | Permit replacing an existing execution log |
| `--stop-on-failure` | Skip remaining tasks after the first failure |

When `--execute` is used, provide at least one success marker or explicitly use
`--allow-exit-code-only`. For real scientific calculations, prefer the program's normal
termination marker instead of relying on the exit code alone.

## 5. Operating modes

### 5.1 Dry run by default

```bash
chem-traversal prototype \
  --root /data/project \
  --extension .inp \
  --software orca \
  --executable /opt/orca/orca
```

A dry run discovers files, creates a task plan, checks the executable, and writes state without
starting the scientific program.

### 5.2 Sequential execution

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

Tasks are sorted by relative path and executed one at a time. This version has no concurrency.

### 5.3 CP2K argument example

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

## 6. State and exit codes

The state file records package and schema versions, plan ID, root, task arguments, input/output/log
paths, task states, exit codes, durations, and summary counts. A snapshot is atomically saved after
each task starts, finishes, or is skipped.

Workflow states:

- `planned`: dry run completed; tasks were not executed;
- `preflight_failed`: the executable failed preflight;
- `running`: execution is in progress;
- `completed`: all tasks succeeded, or no inputs matched;
- `partial_failure`: some tasks succeeded while others failed or were skipped;
- `failed`: no task succeeded.

CLI exit codes:

- `0`: successful dry run or complete execution;
- `1`: preflight failure, task failure, or partial failure;
- `2`: configuration error or safety-gate rejection.

## 7. File-safety rules

- The state file cannot alias an input, output, log, or executable;
- an existing state file must contain a compatible Traversal schema before it can be replaced;
- output and log suffixes cannot contain `/`, `\\`, or parent-directory traversal;
- inputs, outputs, and logs in one plan must use non-conflicting paths;
- execution artifacts must remain inside the task working directory;
- output and log replacement require separate explicit permissions;
- overwrite mode removes stale expected artifacts before checking whether the program recreated them;
- VMD startup commands are injected into the current Tcl script and never modify the user's
  `.vmdrc`.

Keep an independent backup of valuable inputs and inspect the default dry-run plan before executing.

## 8. Failed-run artifact policies

- `keep`: retain everything produced by the run;
- `quarantine`: the default; move newly created, unprotected top-level entries to
  `.failed_artifacts`;
- `delete`: permanently remove newly created, unprotected entries; the user must select it
  explicitly.

The cleaner protects inputs, primary output, execution log, explicit protected paths, and files
that existed before the run.

## 9. Direct subcommands and compatibility scripts

The packaged CLI can invoke common legacy modules without locating repository scripts:

```bash
chem-traversal discover /data/project --extension .inp --json
chem-traversal check-environment orca --executable /opt/orca/orca
chem-traversal run-local --help
chem-traversal run-multiwfn --help
```

`run-local` requires at least one `--success-marker`, or explicit
`--allow-exit-code-only`. `--overwrite-output` and `--overwrite-log` independently control output
and log replacement.

The full source still contains three compatibility scripts:

```bash
PYTHONPATH=src python3 scripts/check_environment.py --help
PYTHONPATH=src python3 scripts/run_local_calculation.py --help
PYTHONPATH=src python3 scripts/run_multiwfn_analysis.py --help
```

- `check_environment.py`: check one local software environment;
- `run_local_calculation.py`: run one preflighted local calculation;
- `run_multiwfn_analysis.py`: pass a reviewed command file to Multiwfn.

## 10. Testing and troubleshooting

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m chem_traversal prototype --help
PYTHONPATH=src python3 scripts/build_standalone.py --output /tmp/chem-traversal.pyz
python3 /tmp/chem-traversal.pyz --version
```

Common problems:

- `ModuleNotFoundError`: install the project or set `PYTHONPATH=src`;
- `not_found`: check `PATH` or provide `--executable`;
- `not_executable`: check executable permissions;
- “log/output already exists”: inspect the old file, then use the matching overwrite option;
- “task artifact path conflict”: adjust the extension set, suffixes, or directory layout;
- “incompatible state schema”: preserve the old state and choose a new state path.

## 11. Not supported yet

- SQLite-backed resume and checkpoint continuation;
- automatic retries, recovery, or resource escalation;
- concurrency, Slurm, or PBS;
- dedicated ORCA/Gaussian/CP2K/VASP calculation adapters;
- unified orchestration from calculation through postprocessing, results, plots, and reports;
- real LLM service calls.

For a guided example, continue with the [English tutorial](TUTORIAL.en.md). For architecture
boundaries, see the [architecture prototype](../ARCHITECTURE_PROTOTYPE.md), currently maintained
in Chinese.
