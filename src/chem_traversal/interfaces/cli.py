"""0.2.0a2.dev0 的统一命令行入口。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

from chem_traversal.modules import CleanupPolicy, KNOWN_SOFTWARE
from chem_traversal.orchestration import PrototypeWorkflow, PrototypeWorkflowConfig
from chem_traversal.version import ARCHITECTURE_VERSION, __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chem-traversal",
        description="Traversal 计算化学工作流",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__} ({ARCHITECTURE_VERSION})",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    prototype = subparsers.add_parser(
        "prototype",
        help="运行 0.2.0a2.dev0 顺序工作流雏形",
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
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command != "prototype":
        return 2
    try:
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
        result = PrototypeWorkflow().run(config)
    except (OSError, ValueError) as error:
        print(f"配置或运行错误：{error}", file=sys.stderr)
        return 2

    snapshot = result.snapshot
    print(f"Traversal 版本：{__version__}")
    print(f"架构版本：{ARCHITECTURE_VERSION}")
    print(f"计划 ID：{snapshot.plan.plan_id}")
    print(f"工作流状态：{snapshot.status.value}")
    print(f"任务数：{len(snapshot.plan.tasks)}")
    print(f"说明：{snapshot.message}")
    print(f"状态文件：{result.state_file}")
    return 0 if result.successful else 1


if __name__ == "__main__":
    raise SystemExit(main())
