"""Path checks shared by preflight and execution."""

from pathlib import Path


def same_file(left: Path, right: Path) -> bool:
    """Compare normalized paths, including existing hard links."""

    if left == right:
        return True
    try:
        return left.samefile(right)
    except FileNotFoundError:
        return False
