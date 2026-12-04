#!/usr/bin/env python3
"""在 Linux 上手动检查本地计算软件部署状态。"""

import sys

from chem_traversal.cli import main as cli_main


def main() -> int:
    return cli_main(["check-environment", *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
