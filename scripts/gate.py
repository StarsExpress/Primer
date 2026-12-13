"""The hook the plugin registers: run `primer gate` from the installed package.

The plugin carries the wiring; the engine is the `primer` package. Without it, this script says so and
exits 0, because a hook may never block a session over a missing install.
"""

from __future__ import annotations

import sys

MISSING = (
    "Primer's Stop hook is registered but the `primer` package is not installed for this Python.\n"
    "Install it: pip install \"primer @ git+https://github.com/StarsExpress/Primer@v0.2.0\"\n"
)


def main() -> int:
    """Forward the hook payload to the package's gate command."""
    try:
        from primer.cli import main as primer_main

    except ModuleNotFoundError:
        sys.stderr.write(MISSING)

        return 0

    return primer_main(["gate", *sys.argv[1:]])


if __name__ == "__main__":
    sys.exit(main())
