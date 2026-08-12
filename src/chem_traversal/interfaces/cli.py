"""Unified packaged command-line interface for Traversal 0.2.0a2.dev1."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

from chem_traversal.api import Traversal
from chem_traversal.modules import (
    CleanupPolicy,
    DiscoveryConfig,
    ExecutionRequest,
    ExitCodeValidator,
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
from chem_traversal.orchestration import PrototypeWorkflowConfig
from chem_traversal.version import ARCHITECTURE_VERSION, __version__


def build_parser() -> argparse.ArgumentParser:
    """Build the public parser without starting external software."""

    parser = argparse.ArgumentParser(
        prog="chem-traversal",
        description="Traversal 计算化学工作流封装程序",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__} ({ARCHITECTURE_VERSION})",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    prototype = subparsers.add_parser(
        "prototype",
        help="运行 0.2.0a2.dev1 顺序工作流",
        description="发现文件、生成计划、预检，并可选顺序执行",
    )
    prototype.add_argument("--root", required=True, type=Path, help="输入根目录")
    prototype.add_argument(
        "--extension",
        action="append",
        required=True,
        dest="extensions",
        help="输入扩展名，可重复指定",
    )
    prototype.add_argument(
        "--software", required=True, choices=tuple(sorted(KNOWN_SOFTWARE))
    )
    prototype.add_argument("--executable", type=Path, help="专业软件完整路径")
    prototype.add_argument("--state-file", type=Path, help="JSON 状态文件")
    prototype.add_argument("--no-recursive", action="store_true")
    prototype.add_argument("--leaf-only", action="store_true")
    prototype.add_argument("--include-hidden", action="store_true")
    prototype.add_argument(
        "--execute",
        action="store_true",
        help="实际执行；省略时只规划并预检",
    )
    prototype.add_argument(
        "--software-arg",
        action="append",
        dest="software_args",
        help=(
            "传给软件的单个参数，可重复；支持 {input_name}、{input_path}、"
            "{prefix}、{workdir}、{relative_path}。以 - 开头时使用 --software-arg=-i"
        ),
    )
    prototype.add_argument("--output-suffix", default=".out")
    prototype.add_argument("--log-suffix", default=".execution.log")
    prototype.add_argument("--success-marker", action="append", default=[])
    prototype.add_argument("--failure-marker", action="append", default=[])
    prototype.add_argument(
        "--allow-exit-code-only",
        action="store_true",
        help="明确允许仅按退出码判断成功",
    )
    prototype.add_argument("--timeout", type=float)
    prototype.add_argument(
        "--cleanup",
        choices=tuple(policy.value for policy in CleanupPolicy),
        default=CleanupPolicy.QUARANTINE.value,
    )
    prototype.add_argument("--overwrite-output", action="store_true")
    prototype.add_argument("--overwrite-log", action="store_true")
    prototype.add_argument("--stop-on-failure", action="store_true")
    prototype.set_defaults(handler=_handle_prototype)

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
    discover.add_argument("--json", action="store_true", dest="as_json")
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
        "--log", type=Path, default=Path("logs/preflight.log")
    )
    preflight.set_defaults(handler=_handle_preflight)

    local = subparsers.add_parser(
        "run-local",
        help="预检并执行一个本地科学计算任务",
        description="框架参数后使用 -- 分隔传给科学软件的参数",
    )
    local.add_argument(
        "software", choices=("orca", "gaussian16", "cp2k", "vasp")
    )
    local.add_argument("--executable", type=Path)
    local.add_argument("--workdir", required=True, type=Path)
    local.add_argument("--input", required=True, type=Path)
    local.add_argument("--output", required=True, type=Path)
    local.add_argument("--execution-log", required=True, type=Path)
    local.add_argument(
        "--preflight-log", type=Path, default=Path("logs/preflight.log")
    )
    local.add_argument("--timeout", type=float)
    local.add_argument(
        "--cleanup",
        choices=tuple(policy.value for policy in CleanupPolicy),
        default=CleanupPolicy.QUARANTINE.value,
    )
    local.add_argument("--success-marker", action="append", default=[])
    local.add_argument("--failure-marker", action="append", default=[])
    local.add_argument("--allow-exit-code-only", action="store_true")
    local.add_argument("--overwrite-output", action="store_true")
    local.add_argument("--overwrite-log", action="store_true")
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
        "--commands", "--recipe", dest="commands", required=True, type=Path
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


def _handle_prototype(args: argparse.Namespace) -> int:
    config = PrototypeWorkflowConfig(
        root=args.root,
        extensions=tuple(args.extensions),
        software=args.software,
        executable=args.executable,
        state_file=args.state_file,
        recursive=not args.no_recursive,
        leaf_directories_only=args.leaf_only,
        include_hidden=args.include_hidden,
        execute=args.execute,
        argument_templates=tuple(args.software_args or ("{input_name}",)),
        output_suffix=args.output_suffix,
        log_suffix=args.log_suffix,
        success_markers=tuple(args.success_marker),
        failure_markers=tuple(args.failure_marker),
        allow_exit_code_only=args.allow_exit_code_only,
        timeout_seconds=args.timeout,
        cleanup_policy=CleanupPolicy(args.cleanup),
        overwrite_output=args.overwrite_output,
        overwrite_log=args.overwrite_log,
        stop_on_failure=args.stop_on_failure,
    )
    result = Traversal().run(config)
    snapshot = result.snapshot
    print(f"Traversal 版本：{__version__}")
    print(f"架构版本：{ARCHITECTURE_VERSION}")
    print(f"计划 ID：{snapshot.plan.plan_id}")
    print(f"工作流状态：{snapshot.status.value}")
    print(f"任务数：{len(snapshot.plan.tasks)}")
    print(f"说明：{snapshot.message}")
    print(f"状态文件：{result.state_file}")
    return 0 if result.successful else 1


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
    if not args.success_marker and not args.allow_exit_code_only:
        raise ValueError(
            "run-local 必须提供 --success-marker；如果明确接受仅按退出码判断，"
            "请使用 --allow-exit-code-only"
        )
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
        overwrite_log=args.overwrite_log,
    )
    validator = (
        OutputMarkerValidator(
            required_markers=tuple(args.success_marker),
            failure_markers=tuple(args.failure_marker),
        )
        if args.success_marker or args.failure_marker
        else ExitCodeValidator()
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
    if not wavefunction.is_file():
        print(f"波函数文件不存在：{wavefunction}", file=sys.stderr)
        return 1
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
