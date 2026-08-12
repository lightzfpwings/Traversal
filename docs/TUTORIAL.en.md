# Traversal Getting-Started Tutorial

English | [简体中文](TUTORIAL.zh-CN.md)

This tutorial exercises the complete unified `0.2.0a2.dev1` path with a local mock program, so
ORCA, CP2K, and other scientific packages are not required. Afterward, you can replace the mock
program with a real executable.

## 1. Prepare the environment

Run these commands from the Traversal repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install -e .
chem-traversal --version
```

You may also skip installation and retain `PYTHONPATH=src python3 -m chem_traversal` at the start
of later commands.

You can also build the same single-file form used by the packaged initial release:

```bash
PYTHONPATH=src python3 scripts/build_standalone.py \
  --output /tmp/chem-traversal-0.2.0a2.dev1.pyz
python3 /tmp/chem-traversal-0.2.0a2.dev1.pyz --version
```

When following the tutorial with the `.pyz`, replace every later `chem-traversal` invocation with
`python3 /tmp/chem-traversal-0.2.0a2.dev1.pyz`. Traversal itself does not need installation, but
Python 3.9 or later is still required.

## 2. Create a tutorial input and mock program

```bash
mkdir -p tutorial_demo/jobs
printf '! HF STO-3G\n* xyz 0 1\nO 0 0 0\n*\n' \
  > tutorial_demo/jobs/water.inp
printf '#!/bin/sh\nprintf "input=%%s\\n" "$1"\nprintf "ORCA TERMINATED NORMALLY\\n"\n' \
  > tutorial_demo/fake_orca
chmod +x tutorial_demo/fake_orca
```

The layout should be:

```text
tutorial_demo/
├── fake_orca
└── jobs/
    └── water.inp
```

The mock only prints the received filename and a normal-termination marker; it performs no
scientific calculation.

## 3. Start with a dry run

```bash
chem-traversal prototype \
  --root tutorial_demo/jobs \
  --extension .inp \
  --software orca \
  --executable tutorial_demo/fake_orca
```

Expected key output:

```text
工作流状态：planned
任务数：1
```

The CLI output is currently Chinese. No `water.out` is created during the dry run. State is stored
at:

```text
tutorial_demo/jobs/.traversal/prototype-state.json
```

Inspect it with:

```bash
python3 -m json.tool \
  tutorial_demo/jobs/.traversal/prototype-state.json
```

Confirm that:

- `package_version` is `0.2.0a2.dev1`;
- `workflow_status` is `planned`;
- `tasks[0].input_file` points to `water.inp`;
- `tasks[0].output_file` points to `water.out`;
- `tasks[0].status` is `planned`.

## 4. Execute explicitly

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

Expected result:

```text
工作流状态：completed
任务数：1
```

The run creates:

```text
tutorial_demo/jobs/water.out
tutorial_demo/jobs/water.execution.log
tutorial_demo/jobs/.traversal/prototype-state.json
```

Inspect the scientific output and execution log:

```bash
sed -n '1,40p' tutorial_demo/jobs/water.out
sed -n '1,80p' tutorial_demo/jobs/water.execution.log
```

`water.out` should contain `ORCA TERMINATED NORMALLY`, and the state summary should report one
successful task.

## 5. Observe overwrite protection

Repeat the previous execution command without overwrite options. The workflow should refuse to
replace the existing output or log and exit with code `1`. Only after confirming that both old files
may be replaced should you run:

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

Output and log replacement use separate permissions so replacing one does not silently authorize
replacement of the other.

## 6. Demonstrate failure and stop-on-failure

Create a failing mock and three inputs:

```bash
printf 'input\n' > tutorial_demo/jobs/a_good.inp
printf 'input\n' > tutorial_demo/jobs/b_bad.inp
printf 'input\n' > tutorial_demo/jobs/c_after.inp
printf '#!/bin/sh\ncase "$1" in\n  *bad*) echo FAILED; exit 7 ;;\n  *) echo OK; exit 0 ;;\nesac\n' \
  > tutorial_demo/fake_batch
chmod +x tutorial_demo/fake_batch
```

Use a fresh directory to avoid colliding with the earlier `water` artifacts:

```bash
mkdir -p tutorial_demo/batch
cp tutorial_demo/jobs/a_good.inp tutorial_demo/batch/
cp tutorial_demo/jobs/b_bad.inp tutorial_demo/batch/
cp tutorial_demo/jobs/c_after.inp tutorial_demo/batch/
```

Run the batch:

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

The expected state is `partial_failure`: `a_good` succeeds, `b_bad` fails, and `c_after` is skipped.
The CLI exits with `1`, and the JSON state records `success`, `failed`, and `skipped` separately.

## 7. Replace the mock with real ORCA

After confirming the real ORCA path and inputs, replace `--executable` with the installed program:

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

Before a real run:

1. remove `--execute` and inspect the dry-run plan;
2. confirm every input's output and log paths;
3. retain independent backups of original inputs and historical outputs;
4. verify success and failure markers against the installed software version;
5. do not use unchecked `--allow-exit-code-only` validation or the `delete` cleanup policy on
   production data.

## 8. Next steps

- Complete options and safety rules: [English user guide](USER_GUIDE.en.md);
- Linux deployment: [local server deployment guide](../INSTALL_LOCAL_SERVER.md), currently Chinese;
- architecture boundaries: [architecture prototype](../ARCHITECTURE_PROTOTYPE.md), currently Chinese;
- release history: [CHANGELOG](../CHANGELOG.md).
