#!/usr/bin/env python3
"""在 Linux 本地执行一个已通过环境预检的专业软件任务。"""

import sys

from chem_traversal.cli import main as cli_main


def main() -> int:
    return cli_main(["run-local", *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
