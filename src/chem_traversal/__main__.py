"""Support ``python -m chem_traversal`` and standalone zip applications."""

from chem_traversal.interfaces.cli import main as cli_main


def main() -> None:
    """Run the CLI while preserving its process exit code."""

    raise SystemExit(cli_main())


if __name__ == "__main__":
    main()
