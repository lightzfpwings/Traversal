#!/usr/bin/env python3
"""把用户指定的命令传递给 Multiwfn。"""

import argparse
import sys
from pathlib import Path

from chem_traversal.modules import (
    MultiwfnAnalyzer,
    MultiwfnAnalysisRequest,
    UserCommandProvider,
    WavefunctionExportResult,
    WavefunctionExportStatus,
    WavefunctionFormat,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="运行 Multiwfn 批处理波函数分析")
    parser.add_argument("--wavefunction", required=True, type=Path)
    parser.add_argument(
        "--format",
        required=True,
        choices=tuple(item.value for item in WavefunctionFormat),
    )
    parser.add_argument("--multiwfn", required=True, type=Path)
    parser.add_argument(
        "--commands",
        "--recipe",
        dest="commands",
        required=True,
        type=Path,
        help="逐行保存 Multiwfn 命令的文本文件",
    )
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--log", required=True, type=Path)
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--success-marker", action="append", default=[])
    parser.add_argument("--failure-marker", action="append", default=[])
    parser.add_argument("--expect-file", action="append", type=Path, default=[])
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    wavefunction = args.wavefunction.expanduser().resolve(strict=False)
    commands_path = args.commands.expanduser().resolve(strict=False)
    if not commands_path.is_file():
        print(f"命令文件不存在：{commands_path}", file=sys.stderr)
        return 1

    commands = tuple(commands_path.read_text(encoding="utf-8").splitlines())
    # 该脚本面向已经由上一步生成的文件，因此构造一个成功的导出结果，
    # 后续分析器仍会重新执行格式校验。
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
    result = MultiwfnAnalyzer().analyze(request)
    stream = sys.stdout if result.successful else sys.stderr
    print(f"分析状态：{result.status.value}", file=stream)
    print(f"说明：{result.message}", file=stream)
    print(f"原始日志：{result.log_file}", file=stream)
    print(f"JSON 摘要：{result.summary_file}", file=stream)
    return 0 if result.successful else 1


if __name__ == "__main__":
    raise SystemExit(main())
