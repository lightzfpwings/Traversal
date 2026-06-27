#!/usr/bin/env python3
"""在 Linux 上手动检查本地计算软件部署状态。"""

import argparse
from pathlib import Path

from chem_traversal.modules import (
    LocalEnvironmentPreflight,
    PreflightConfig,
    PreflightFailedError,
    PreflightGate,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="检查本地计算软件是否可用")
    parser.add_argument(
        "software",
        choices=("orca", "gaussian16", "cp2k", "vasp", "multiwfn"),
        help="需要检查的软件",
    )
    parser.add_argument(
        "--executable",
        type=Path,
        help="可执行程序的完整路径；省略时从 PATH 搜索",
    )
    parser.add_argument(
        "--check-version",
        action="store_true",
        help="执行安全版本探测；Gaussian16/VASP 需要另行配置探测参数",
    )
    parser.add_argument(
        "--log",
        type=Path,
        default=Path("logs/preflight.log"),
        help="错误日志路径，默认：logs/preflight.log",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = LocalEnvironmentPreflight().check(
        PreflightConfig(
            software=args.software,
            executable=args.executable,
            check_version=args.check_version,
        )
    )

    try:
        # 门禁失败会先展示并记录错误，然后通过异常终止当前程序。
        PreflightGate().require_ready([result], args.log)
    except PreflightFailedError:
        return 1

    print(f"环境预检通过：{result.software} ({result.executable})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
