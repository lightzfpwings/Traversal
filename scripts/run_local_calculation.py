#!/usr/bin/env python3
"""在 Linux 本地执行一个已通过环境预检的专业软件任务。"""

import argparse
import sys
from pathlib import Path

from chem_traversal.modules import (
    CleanupPolicy,
    ExecutionRequest,
    LocalCalculationRunner,
    LocalEnvironmentPreflight,
    OutputMarkerValidator,
    PreflightConfig,
    PreflightFailedError,
    PreflightGate,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="预检并调用本地专业计算软件",
        epilog="软件参数必须放在 -- 后，例如：-- water.inp",
    )
    parser.add_argument(
        "software", choices=("orca", "gaussian16", "cp2k", "vasp")
    )
    parser.add_argument("--executable", type=Path, help="软件可执行程序路径")
    parser.add_argument("--workdir", required=True, type=Path, help="计算工作目录")
    parser.add_argument("--input", required=True, type=Path, help="原始输入文件")
    parser.add_argument("--output", required=True, type=Path, help="主输出文件")
    parser.add_argument(
        "--execution-log", required=True, type=Path, help="本次计算执行日志"
    )
    parser.add_argument(
        "--preflight-log",
        type=Path,
        default=Path("logs/preflight.log"),
        help="环境预检错误日志",
    )
    parser.add_argument("--timeout", type=float, help="最长运行秒数")
    parser.add_argument(
        "--cleanup",
        choices=tuple(policy.value for policy in CleanupPolicy),
        default=CleanupPolicy.QUARANTINE.value,
        help="失败文件策略，默认 quarantine",
    )
    parser.add_argument(
        "--success-marker",
        action="append",
        default=[],
        help="输出中必须出现的成功标志，可以重复指定",
    )
    parser.add_argument(
        "--failure-marker",
        action="append",
        default=[],
        help="输出中不能出现的失败标志，可以重复指定",
    )
    parser.add_argument(
        "--overwrite-output", action="store_true", help="允许覆盖已经存在的输出文件"
    )
    parser.add_argument(
        "--overwrite-log", action="store_true", help="允许覆盖已经存在的执行日志"
    )
    # 手工以 -- 为边界切分参数，避免专业软件自己的 -i 等选项被本程序解析。
    raw_arguments = sys.argv[1:]
    if "--" in raw_arguments:
        separator_index = raw_arguments.index("--")
        framework_arguments = raw_arguments[:separator_index]
        command_arguments = raw_arguments[separator_index + 1 :]
    else:
        framework_arguments = raw_arguments
        command_arguments = []

    args = parser.parse_args(framework_arguments)
    args.command_arguments = command_arguments
    return args


def main() -> int:
    args = parse_args()
    command_arguments = tuple(args.command_arguments)

    preflight = LocalEnvironmentPreflight().check(
        PreflightConfig(software=args.software, executable=args.executable)
    )
    try:
        PreflightGate().require_ready([preflight], args.preflight_log)
    except PreflightFailedError:
        return 1

    request = ExecutionRequest(
        arguments=command_arguments,
        work_directory=args.workdir,
        input_file=args.input,
        output_file=args.output,
        log_file=args.execution_log,
        timeout_seconds=args.timeout,
        cleanup_policy=CleanupPolicy(args.cleanup),
        overwrite_output=args.overwrite_output,
        overwrite_log=args.overwrite_log,
    )
    validator = OutputMarkerValidator(
        required_markers=tuple(args.success_marker),
        failure_markers=tuple(args.failure_marker),
    )
    result = LocalCalculationRunner().run(preflight, request, validator)

    stream = sys.stdout if result.successful else sys.stderr
    print(f"计算状态：{result.status.value}", file=stream)
    print(f"说明：{result.message}", file=stream)
    print(f"执行日志：{result.log_file}", file=stream)
    return 0 if result.successful else 1


if __name__ == "__main__":
    raise SystemExit(main())
