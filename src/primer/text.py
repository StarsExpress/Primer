"""Text helpers shared by the command line and the gate."""

from __future__ import annotations


def printable(text: str) -> str:
    """Escape what cannot be printed: a file name that is not UTF-8 reaches Python as a surrogate."""
    return text.encode("utf-8", "backslashreplace").decode("utf-8")
