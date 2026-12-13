"""Stop hook: the repository's own gate, run once per change.

The checks are the two this repository can actually pass in a couple of seconds:
`python -m tools.check_code_style` and `pytest -q`. They run only when the session changed the
repository: `post_write` noted a write, or a file differs from the snapshot `session_snapshot.py`
took when the session started.

A failing check blocks the stop once and lists what failed, so the model carries on and fixes it. A
second Stop in the same turn only warns, so a check that cannot pass cannot loop forever. Cache
files are removed after the checks, pass or fail.

This is the repository's gate, not the product's: `primer gate` in `src/primer/` is what a project
that depends on Primer runs through its policy. Here there is no policy and no private folder, so
the two checks are the honest ones, and the gate says which it did not run.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import Any

from cache_files import remove_cache_files
from hook_common import (
    changed_since_snapshot,
    marker_path,
    read_event,
    read_written_paths,
    repo_root,
    session_concerns_repo,
    take_snapshot,
)

# Tests replace the real checks with a JSON list of {"name": ..., "command": [...]}.
CHECKS_VARIABLE = "PRIMER_HOOK_CHECKS"
CHECK_TIMEOUT_SECONDS = 540
OUTPUT_TAIL_LINES = 20

CHANGED_PATHS_SHOWN = 5


def default_checks() -> list[dict[str, Any]]:
    """The two checks this repository runs: the style tool, then the tests."""
    return [
        {
            "name": "python -m tools.check_code_style",
            "command": [sys.executable, "-m", "tools.check_code_style"],
        },
        {
            "name": "pytest -q",
            "command": [sys.executable, "-m", "pytest", "-q"],
        },
    ]


def build_checks() -> list[dict[str, Any]]:
    """The checks to run: the test override when it is set, else the repository's own two."""
    override = os.environ.get(CHECKS_VARIABLE, "")

    if not override:
        return default_checks()

    try:
        return json.loads(override)

    except json.JSONDecodeError:
        return default_checks()


def tail_of(output: str) -> str:
    """The last few non-empty lines of some output."""
    lines = [line for line in output.strip().splitlines() if line.strip()]

    return "\n".join(lines[-OUTPUT_TAIL_LINES:])


def run_check(check: dict[str, Any]) -> dict[str, Any]:
    """Run one check in the repository root; the result holds the name, whether it passed and the output tail."""
    try:
        done = subprocess.run(
            check["command"],
            cwd=str(repo_root()),
            capture_output=True,
            text=True,
            timeout=CHECK_TIMEOUT_SECONDS,
        )

    except (OSError, subprocess.TimeoutExpired) as error:
        return {
            "name": check["name"],
            "passed": False,
            "output": f"could not run: {error}",
        }

    return {
        "name": check["name"],
        "passed": done.returncode == 0,
        "output": tail_of((done.stdout or "") + (done.stderr or "")),
    }


def describe(failed: list[dict[str, Any]], changed_paths: list[str]) -> str:
    """The text the model reads: which checks failed, their output tail, and what changed."""
    shown = changed_paths[:CHANGED_PATHS_SHOWN]
    more = len(changed_paths) - len(shown)
    summary = ", ".join(shown) + (f" (+{more} more)" if more else "")
    lines = ["Primer's gate failed. Fix these, then stop again:", ""]

    for result in failed:
        lines.append(f"[{result['name']}]")

        if result["output"]:
            lines.append(result["output"])

        lines.append("")

    if summary:
        lines += [f"changed: {summary}", ""]

    lines.append("This gate blocks once per change; the next stop only warns.")

    return "\n".join(lines)


def main() -> None:
    """Run the checks for a session that changed the repository; block once, then only warn."""
    event = read_event()
    session_id = event.get("session_id") or ""
    marker = marker_path(session_id)
    changed_paths = changed_since_snapshot(session_id)

    if not marker.exists() and not changed_paths:
        if session_concerns_repo(event.get("cwd") or ""):
            remove_cache_files(repo_root())

        return

    changed_paths = [*read_written_paths(marker), *changed_paths]
    results = [run_check(check) for check in build_checks()]
    remove_cache_files(repo_root())
    failed = [result for result in results if not result["passed"]]

    if not failed:
        marker.unlink(missing_ok=True)
        take_snapshot(session_id)

        return

    description = describe(failed, changed_paths)

    if event.get("stop_hook_active"):
        print(json.dumps({"systemMessage": description}))

        return

    print(json.dumps({"decision": "block", "reason": description}))


if __name__ == "__main__":
    main()
