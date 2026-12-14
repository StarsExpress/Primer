"""Run Blusher for the write hooks, and say how to install it.

The write hooks call the appearance checker before and after a write. Blusher is a development
dependency pinned in `requirements-dev.txt`, so the hook's interpreter may not have it; a missing
checker is a setup problem, and the Stop gate reports it rather than a write being refused.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

INSTALL_HINT = "python -m pip install -r requirements-dev.txt"
TIMEOUT_SECONDS = 60


def available() -> bool:
    """Whether the interpreter that runs the hook can import Blusher."""
    return importlib.util.find_spec("blusher") is not None


def run(
    arguments: list[str],
    content: str | None = None,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str] | None:
    """Run `blusher check` with the arguments; None when it could not be started."""
    try:
        return subprocess.run(
            [sys.executable, "-m", "blusher", "check", *arguments],
            input=content,
            encoding="utf-8",
            capture_output=True,
            cwd=str(cwd) if cwd is not None else None,
            timeout=TIMEOUT_SECONDS,
        )

    except (OSError, subprocess.TimeoutExpired):
        return None


def findings(done: subprocess.CompletedProcess[str]) -> str:
    """What Blusher printed, findings or error, without blank noise."""
    return "\n".join(
        part.strip() for part in (done.stdout, done.stderr) if part.strip()
    )
