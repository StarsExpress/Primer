"""The DSH hook: run `primer gate` from the installed package.

The bundle carries the wiring; the engine is the `primer` package. Without it, this script says so in a
`systemMessage` and exits 0, because a missing install is not a leak and must never block a session.
"""

from __future__ import annotations

import json
import sys

INSTALL_HINT = 'pip install "primer @ git+https://github.com/StarsExpress/Primer@v0.5.1"'


def missing_message() -> str:
    """What the user sees when the hook ran a Python that cannot import the package."""
    return (
        "Primer is registered as a DSH plugin, but the `primer` package is not importable by the "
        f"interpreter that ran this hook ({sys.executable}), so no leak check ran. Install it for that "
        f"interpreter ({INSTALL_HINT})."
    )


def main() -> int:
    """Forward the hook payload to the package's gate command."""
    try:
        from primer.cli import main as primer_main

    except ModuleNotFoundError:
        print(json.dumps({"systemMessage": missing_message()}))

        return 0

    return primer_main(["gate", *sys.argv[1:]])


if __name__ == "__main__":
    sys.exit(main())
