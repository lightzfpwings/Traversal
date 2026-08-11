"""Unified command-line wrapper for the packaged initial Traversal release."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

from .api import Traversal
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
    return 0


def _handle_local(args: argparse.Namespace) -> int:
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
    if argv and argv[0] == "run-local" and "--" in argv:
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
