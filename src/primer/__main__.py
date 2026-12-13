"""`python -m primer ...` is the same as the `primer` command."""

import sys

from primer.cli import main

if __name__ == "__main__":
    sys.exit(main())
