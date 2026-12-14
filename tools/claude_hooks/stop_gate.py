"""Stop hook: the repository's own gate, run once per change.

The checks are the two this repository can pass in a couple of seconds: `blusher check .` and
`pytest -q`. They run only when the session changed the repository: `post_write` noted a write, or a
file differs from the snapshot `session_snapshot.py` took when the session started.

Blusher is a development dependency pinned in `requirements-dev.txt`. When the hook's interpreter does
not have it, the appearance check is reported as "did not run" and never blocks: a missing development
tool is not a defect in the deliverable, and CI runs the check anyway.

A failing check blocks the stop once and lists what failed, so the model carries on and fixes it. A
second Stop in the same turn only warns, so a check that cannot pass cannot loop forever. Cache files
are removed after the checks, pass or fail.

This is the repository's gate, not the product's: `primer gate` in `src/primer/` is what a project that
depends on Primer runs through its policy. Here there is no policy and no private folder, so the two
checks are the honest ones, and the gate says which it did not run.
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
APPEARANCE_INSTALL_HINT = "python -m pip install -r requirements-dev.txt"

CHANGED_PATHS_SHOWN = 5


def default_checks() -> list[dict[str, Any]]:
    """The two checks this repository runs: Blusher's appearance check, then the tests."""
    return [
        {
            "name": "blusher check .",
            "command": [sys.executable, "-m", "blusher", "check", "."],
            "probe": [sys.executable, "-c", "import blusher"],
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


def probe_passes(command: list[str]) -> bool:
    """Whether a check's probe command succeeds, so the check has something to run."""
    try:
        done = subprocess.run(
            command,
            cwd=str(repo_root()),
            capture_output=True,
            encoding="utf-8",
            timeout=CHECK_TIMEOUT_SECONDS,
        )

    except (OSError, subprocess.TimeoutExpired):
        return False

    return done.returncode == 0


def run_check(check: dict[str, Any]) -> dict[str, Any]:
    """Run one check in the repository root; the result holds the name, its status and the output tail."""
    probe = check.get("probe")

    if probe and not probe_passes(probe):
        return {
            "name": check["name"],
            "status": "skipped",
            "output": f"did not run: run `{APPEARANCE_INSTALL_HINT}`",
        }

    try:
        done = subprocess.run(
            check["command"],
            cwd=str(repo_root()),
            capture_output=True,
            encoding="utf-8",
            timeout=CHECK_TIMEOUT_SECONDS,
        )

    except (OSError, subprocess.TimeoutExpired) as error:
        return {
            "name": check["name"],
            "status": "failed",
            "output": f"could not run: {error}",
        }

    return {
        "name": check["name"],
        "status": "passed" if done.returncode == 0 else "failed",
        "output": tail_of((done.stdout or "") + (done.stderr or "")),
    }


def describe(
    failed: list[dict[str, Any]],
    changed_paths: list[str],
    skipped: list[dict[str, Any]],
) -> str:
    """The text the model reads: which checks failed, what did not run, and what changed."""
    shown = changed_paths[:CHANGED_PATHS_SHOWN]
    more = len(changed_paths) - len(shown)
    summary = ", ".join(shown) + (f" (+{more} more)" if more else "")
    lines = ["Primer's gate failed. Fix these, then stop again:", ""]

    for result in failed:
        lines.append(f"[{result['name']}]")

        if result["output"]:
            lines.append(result["output"])

        lines.append("")

    if skipped:
        lines.append("did not run:")

        for result in skipped:
            lines.append(f"  {result['name']}: {result['output']}")

        lines.append("")

    if summary:
        lines += [f"changed: {summary}", ""]

    lines.append("This gate blocks once per change; the next stop only warns.")

    return "\n".join(lines)


def describe_skipped(skipped: list[dict[str, Any]]) -> str:
    """The warning when no check failed but one could not run."""
    lines = ["Primer's gate did not run some checks:"]

    for result in skipped:
        lines.append(f"  {result['name']}: {result['output']}")

    lines.append("Nothing is blocked; CI still runs the appearance check.")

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
    failed = [result for result in results if result["status"] == "failed"]
    skipped = [result for result in results if result["status"] == "skipped"]

    if not failed:
        marker.unlink(missing_ok=True)
        take_snapshot(session_id)

        if skipped:
            print(json.dumps({"systemMessage": describe_skipped(skipped)}))

        return

    description = describe(failed, changed_paths, skipped)

    if event.get("stop_hook_active"):
        print(json.dumps({"systemMessage": description}))

        return

    print(json.dumps({"decision": "block", "reason": description}))


if __name__ == "__main__":
    main()
