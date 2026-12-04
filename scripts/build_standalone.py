#!/usr/bin/env python3
"""Build a dependency-free Python zip application for the initial release."""

from __future__ import annotations

import argparse
import stat
import sys
import zipapp
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT_ROOT / "src"
sys.path.insert(0, str(SOURCE_ROOT))

from chem_traversal.version import __version__  # noqa: E402


def _include(path: Path) -> bool:
    return (
        not path.name.endswith((".pyc", ".pyo"))
        and not any(
            part.startswith(".") or part == "__pycache__" or part.endswith(".egg-info")
            for part in path.parts
        )
    )


def build(output: Path) -> Path:
    """Create the executable ``.pyz`` archive and return its absolute path."""

    target = output.expanduser().resolve(strict=False)
    target.parent.mkdir(parents=True, exist_ok=True)
    zipapp.create_archive(
        SOURCE_ROOT,
        target=target,
        interpreter="/usr/bin/env python3",
        main="chem_traversal.cli:main",
        filter=_include,
        compressed=True,
    )
    target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description="构建 Traversal 标准库独立封装程序")
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "dist" / f"chem-traversal-{__version__}.pyz",
    )
    args = parser.parse_args()
    print(build(args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
