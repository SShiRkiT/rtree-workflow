"""Enable `python -m rtree_workflow` as a CLI entry point."""

from __future__ import annotations

import sys
from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    """Dispatch `python -m rtree_workflow <args>` to the CLI."""
    from .cli import main as cli_main

    return cli_main(list(sys.argv[1:]) if argv is None else list(argv))


if __name__ == "__main__":
    raise SystemExit(main())
