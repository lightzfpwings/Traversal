"""Unified command-line wrapper for the packaged initial Traversal release."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

from .api import Traversal
from .batch import BatchExecutionConfig, JobPreparationConfig
from .modules import (
    CleanupPolicy,
    DiscoveryConfig,
    ExecutionRequest,
    KNOWN_SOFTWARE,
    MultiwfnAnalysisRequest,
    OutputMarkerValidator,
    PreflightConfig,
    PreflightFailedError,
    UserCommandProvider,
    WavefunctionExportResult,
    WavefunctionExportStatus,
    WavefunctionFormat,
)
from .version import __version__


def build_parser() -> argparse.ArgumentParser:
    """Build the public command parser without performing any work."""

    parser = argparse.ArgumentParser(
        prog="chem-traversal",
        description="Traversal 初代模块封装程序",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__} (initial-packaged)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    discover = subparsers.add_parser(
        "discover",
        help="发现计算输入文件，不启动外部软件",
    )
    discover.add_argument("root", type=Path, help="扫描根目录")
    discover.add_argument(
        "--extension",
        action="append",
        required=True,
        dest="extensions",
        help="输入扩展名，可重复指定",
    )
    discover.add_argument("--no-recursive", action="store_true")
    discover.add_argument("--leaf-only", action="store_true")
    discover.add_argument("--include-hidden", action="store_true")
    discover.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="以 JSON 数组输出发现结果",
    )
    discover.set_defaults(handler=_handle_discover)

    prepare = subparsers.add_parser(
        "prepare-jobs",
        help="把输入文件安全复制到一任务一目录的 jobs 结构",
    )
    prepare.add_argument("input_root", type=Path, help="原始输入文件根目录")
    prepare.add_argument("--jobs-root", required=True, type=Path)
    prepare.add_argument("--extension", action="append", dest="extensions")
    prepare.add_argument("--no-recursive", action="store_true")
    prepare.add_argument("--manifest", type=Path)
    prepare.add_argument("--json", action="store_true", dest="as_json")
    prepare.set_defaults(handler=_handle_prepare_jobs)

    preflight = subparsers.add_parser(
        "check-environment",
        aliases=["check"],
        help="检查本地科学软件路径和执行权限",
    )
    preflight.add_argument("software", choices=tuple(sorted(KNOWN_SOFTWARE)))
    preflight.add_argument("--executable", type=Path)
    preflight.add_argument("--check-version", action="store_true")
    preflight.add_argument(
        "--log",
        type=Path,
        default=Path("logs/preflight.log"),
    )
    preflight.set_defaults(handler=_handle_preflight)

    local = subparsers.add_parser(
        "run-local",
        help="预检并执行一个本地科学计算任务",
        description="框架参数后使用 -- 分隔传给科学软件的参数",
    )
    local.add_argument(
        "software",
        choices=("orca", "gaussian16", "cp2k", "vasp"),
    )
    local.add_argument("--executable", type=Path)
    local.add_argument("--workdir", required=True, type=Path)
    local.add_argument("--input", required=True, type=Path)
    local.add_argument("--output", required=True, type=Path)
    local.add_argument("--execution-log", required=True, type=Path)
    local.add_argument(
        "--preflight-log",
        type=Path,
        default=Path("logs/preflight.log"),
    )
    local.add_argument("--timeout", type=float)
    local.add_argument(
        "--cleanup",
        choices=tuple(policy.value for policy in CleanupPolicy),
        default=CleanupPolicy.QUARANTINE.value,
    )
    local.add_argument("--success-marker", action="append", default=[])
    local.add_argument("--failure-marker", action="append", default=[])
    local.add_argument("--overwrite-output", action="store_true")
    local.set_defaults(handler=_handle_local)

    batch = subparsers.add_parser(
        "run-batch",
        help="准备输入目录并顺序执行本地批次",
        description=(
            "先安全建立一任务一目录，再逐个执行；科学软件参数可在 -- 后使用"
            " {input_name} 等占位符"
        ),
    )
    batch.add_argument("software", choices=("orca", "cp2k"))
    batch.add_argument("input_root", type=Path, help="原始输入文件根目录")
    batch.add_argument("--jobs-root", required=True, type=Path)
    batch.add_argument("--extension", action="append", dest="extensions")
    batch.add_argument("--no-recursive", action="store_true")
    batch.add_argument("--manifest", type=Path)
    batch.add_argument("--summary", type=Path)
    batch.add_argument("--executable", type=Path)
    batch.add_argument("--check-version", action="store_true")
    batch.add_argument(
        "--preflight-log",
        type=Path,
        default=Path("logs/preflight.log"),
    )
    batch.add_argument("--timeout", type=float)
    batch.add_argument(
        "--cleanup",
        choices=tuple(policy.value for policy in CleanupPolicy),
        default=CleanupPolicy.QUARANTINE.value,
    )
    batch.add_argument("--success-marker", action="append", default=None)
    batch.add_argument("--failure-marker", action="append", default=None)
    batch.add_argument(
        "--rerun-failed",
        action="store_true",
        help="归档已有未通过验证的任务现场后重跑",
    )
    batch.add_argument("--stop-on-failure", action="store_true")
    batch.set_defaults(handler=_handle_batch)

    multiwfn = subparsers.add_parser(
        "run-multiwfn",
        help="把用户命令文件传递给 Multiwfn",
    )
    multiwfn.add_argument("--wavefunction", required=True, type=Path)
    multiwfn.add_argument(
        "--format",
        required=True,
        choices=tuple(item.value for item in WavefunctionFormat),
    )
    multiwfn.add_argument("--multiwfn", required=True, type=Path)
    multiwfn.add_argument(
        "--commands",
        "--recipe",
        dest="commands",
        required=True,
        type=Path,
    )
    multiwfn.add_argument("--workdir", required=True, type=Path)
    multiwfn.add_argument("--log", required=True, type=Path)
    multiwfn.add_argument("--summary", type=Path)
    multiwfn.add_argument("--timeout", type=float, default=300.0)
    multiwfn.add_argument("--success-marker", action="append", default=[])
    multiwfn.add_argument("--failure-marker", action="append", default=[])
    multiwfn.add_argument("--expect-file", action="append", type=Path, default=[])
    multiwfn.add_argument("--overwrite", action="store_true")
    multiwfn.set_defaults(handler=_handle_multiwfn)

    return parser


def _handle_discover(args: argparse.Namespace) -> int:
    files = Traversal().discover(
        DiscoveryConfig(
            root=args.root,
            extensions=tuple(args.extensions),
            recursive=not args.no_recursive,
            leaf_directories_only=args.leaf_only,
            include_hidden=args.include_hidden,
        )
    )
    if args.as_json:
        payload = [
            {
                "path": str(item.path),
                "relative_path": str(item.relative_path),
                "directory": str(item.directory),
                "filename": item.filename,
                "prefix": item.prefix,
                "extension": item.extension,
            }
            for item in files
        ]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for item in files:
            print(item.relative_path)
    return 0


def _handle_prepare_jobs(args: argparse.Namespace) -> int:
    result = Traversal().prepare_jobs(
        JobPreparationConfig(
            input_root=args.input_root,
            jobs_root=args.jobs_root,
            extensions=tuple(args.extensions or (".inp",)),
            recursive=not args.no_recursive,
            manifest_file=args.manifest,
        )
    )
    payload = {
        "input_root": str(result.input_root),
        "jobs_root": str(result.jobs_root),
        "manifest_file": str(result.manifest_file),
        "job_count": len(result.jobs),
        "copied_count": result.copied_count,
        "reused_count": result.reused_count,
    }
    if args.as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"任务准备完成：{len(result.jobs)}")
        print(f"新复制：{result.copied_count}；安全复用：{result.reused_count}")
        print(f"任务清单：{result.manifest_file}")
    return 0


def _handle_preflight(args: argparse.Namespace) -> int:
    traversal = Traversal()
    result = traversal.check_environment(
        PreflightConfig(
            software=args.software,
            executable=args.executable,
            check_version=args.check_version,
        )
    )
    try:
        traversal.require_environment([result], args.log)
    except PreflightFailedError:
        return 1
    print(f"环境预检通过：{result.software} ({result.executable})")
    if result.version_output:
        print(f"识别版本：{result.version_output}")
    return 0


def _handle_local(args: argparse.Namespace) -> int:
    _require_distinct_local_control_paths(args)
    traversal = Traversal()
    preflight = traversal.check_environment(
        PreflightConfig(software=args.software, executable=args.executable)
    )
    try:
        traversal.require_environment([preflight], args.preflight_log)
    except PreflightFailedError:
        return 1

    request = ExecutionRequest(
        arguments=tuple(args.software_arguments),
        work_directory=args.workdir,
        input_file=args.input,
        output_file=args.output,
        log_file=args.execution_log,
        timeout_seconds=args.timeout,
        cleanup_policy=CleanupPolicy(args.cleanup),
        overwrite_output=args.overwrite_output,
    )
    validator = OutputMarkerValidator(
        required_markers=tuple(args.success_marker),
        failure_markers=tuple(args.failure_marker),
    )
    result = traversal.run_local(preflight, request, validator)
    stream = sys.stdout if result.successful else sys.stderr
    print(f"计算状态：{result.status.value}", file=stream)
    print(f"说明：{result.message}", file=stream)
    print(f"执行日志：{result.log_file}", file=stream)
    return 0 if result.successful else 1


def _handle_batch(args: argparse.Namespace) -> int:
    defaults = {
        "orca": {
            "arguments": ("{input_name}",),
            "success": ("ORCA TERMINATED NORMALLY",),
            "failure": ("ORCA finished by error termination",),
        },
        "cp2k": {
            "arguments": ("-i", "{input_name}"),
            "success": ("PROGRAM ENDED AT",),
            "failure": (),
        },
    }[args.software]
    software_arguments = tuple(args.software_arguments) or defaults["arguments"]
    success_markers = tuple(args.success_marker or defaults["success"])
    failure_markers = tuple(args.failure_marker or defaults["failure"])
    jobs_root = args.jobs_root.expanduser().resolve(strict=False)
    summary_file = args.summary or (jobs_root / "batch-summary.json")
    input_root = args.input_root.expanduser().resolve(strict=False)
    preflight_log = args.preflight_log.expanduser().resolve(strict=False)
    if (
        preflight_log == input_root
        or input_root in preflight_log.parents
        or preflight_log == jobs_root
        or jobs_root in preflight_log.parents
    ):
        raise ValueError("批次预检日志必须位于输入根目录和 jobs 根目录之外")

    traversal = Traversal()
    preflight = traversal.check_environment(
        PreflightConfig(
            software=args.software,
            executable=args.executable,
            check_version=args.check_version,
        )
    )
    try:
        traversal.require_environment([preflight], args.preflight_log)
    except PreflightFailedError:
        return 1

    preparation = traversal.prepare_jobs(
        JobPreparationConfig(
            input_root=args.input_root,
            jobs_root=jobs_root,
            extensions=tuple(args.extensions or (".inp",)),
            recursive=not args.no_recursive,
            manifest_file=args.manifest,
        )
    )
    result = traversal.run_batch(
        preflight,
        preparation,
        BatchExecutionConfig(
            software=args.software,
            summary_file=summary_file,
            argument_template=software_arguments,
            required_markers=success_markers,
            failure_markers=failure_markers,
            timeout_seconds=args.timeout,
            cleanup_policy=CleanupPolicy(args.cleanup),
            rerun_failed=args.rerun_failed,
            stop_on_failure=args.stop_on_failure,
        ),
    )
    successful = sum(
        task.status.value in ("success", "skipped_success")
        for task in result.tasks
    )
    failed = len(result.tasks) - successful
    stream = sys.stdout if result.successful else sys.stderr
    print(f"批次状态：{'success' if result.successful else 'incomplete'}", file=stream)
    print(
        f"任务总数：{len(result.tasks)}；成功或已完成：{successful}；其他：{failed}",
        file=stream,
    )
    print(f"批次摘要：{result.summary_file}", file=stream)
    return 0 if result.successful else 1


def _require_distinct_local_control_paths(args: argparse.Namespace) -> None:
    """Protect a run-local input/output/log before preflight can archive a log."""

    workdir = args.workdir.expanduser().resolve(strict=False)

    def resolve(path: Path) -> Path:
        expanded = path.expanduser()
        if not expanded.is_absolute():
            expanded = workdir / expanded
        return expanded.resolve(strict=False)

    input_file = resolve(args.input)
    output_file = resolve(args.output)
    execution_log = resolve(args.execution_log)
    preflight_log = args.preflight_log.expanduser().resolve(strict=False)
    paths = {
        "输入文件": input_file,
        "输出文件": output_file,
        "执行日志": execution_log,
        "预检日志": preflight_log,
    }
    values = list(paths.items())
    for index, (left_name, left_path) in enumerate(values):
        for right_name, right_path in values[index + 1 :]:
            if left_path == right_path:
                raise ValueError(
                    f"{left_name}和{right_name}不能使用同一路径：{left_path}"
                )


def _handle_multiwfn(args: argparse.Namespace) -> int:
    wavefunction = args.wavefunction.expanduser().resolve(strict=False)
    commands_path = args.commands.expanduser().resolve(strict=False)
    if not commands_path.is_file():
        print(f"命令文件不存在：{commands_path}", file=sys.stderr)
        return 1

    commands = tuple(commands_path.read_text(encoding="utf-8").splitlines())
    export_result = WavefunctionExportResult(
        status=WavefunctionExportStatus.SUCCESS,
        wavefunction_format=WavefunctionFormat(args.format),
        source_file=wavefunction,
        output_file=wavefunction,
        log_file=wavefunction.with_suffix(f"{wavefunction.suffix}.export.log"),
        command=(),
        return_code=0,
        message="使用已有文本波函数文件",
        duration_seconds=0.0,
    )
    request = MultiwfnAnalysisRequest(
        export_result=export_result,
        executable=args.multiwfn,
        command_provider=UserCommandProvider(commands),
        work_directory=args.workdir,
        log_file=args.log,
        summary_file=args.summary,
        expected_output_files=tuple(args.expect_file),
        success_markers=tuple(args.success_marker),
        failure_markers=tuple(args.failure_marker),
        timeout_seconds=args.timeout,
        overwrite_outputs=args.overwrite,
    )
    result = Traversal().analyze_multiwfn(request)
    stream = sys.stdout if result.successful else sys.stderr
    print(f"分析状态：{result.status.value}", file=stream)
    print(f"说明：{result.message}", file=stream)
    print(f"原始日志：{result.log_file}", file=stream)
    print(f"JSON 摘要：{result.summary_file}", file=stream)
    return 0 if result.successful else 1


def _split_forwarded_arguments(argv: list[str]) -> tuple[list[str], tuple[str, ...]]:
    if argv and argv[0] in ("run-local", "run-batch") and "--" in argv:
        separator = argv.index("--")
        return argv[:separator], tuple(argv[separator + 1 :])
    return argv, ()


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the packaged CLI and return a process exit code."""

    raw_arguments = list(sys.argv[1:] if argv is None else argv)
    framework_arguments, software_arguments = _split_forwarded_arguments(raw_arguments)
    try:
        args = build_parser().parse_args(framework_arguments)
        args.software_arguments = software_arguments
        return int(args.handler(args))
    except (OSError, ValueError) as error:
        print(f"配置或运行错误：{error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
