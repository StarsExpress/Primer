"""One command hook for every event: send the event to the matching script in `tools/claude_hooks/`.

The bridge reads its hook config once when the plugin loads, so the commands in `hooks.json` never
change; this dispatcher is what routes an event to the repository's scripts, and adds the one guard
the bridge cannot: a cap on consecutive Stop blocks.

Why the cap: `stop_gate.py` only warns once the event says `stop_hook_active`, and the bridge always
reports `false` because it has no second-Stop flag of its own. Without a cap, a gate a session cannot
satisfy would force another model turn forever. The first Stop blocks; after that the dispatcher
tells the gate what Claude Code would, and the gate only warns, until the gate passes on its own.

The counter is only reset by a pass, never by a warning, so the block cannot come back on the next
Stop. That is the one place this file is deliberately different from the dispatcher it was adapted
from, which counted an exit code its gate never returns.

Every delivered event is appended to `events.jsonl` next to this file (rotated at 1 MB), so the
wiring can be checked from the outside.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO_ROOT_VARIABLE = "PRIMER_DSH_HOOKS_ROOT"
STATE_DIR_VARIABLE = "PRIMER_HOOK_STATE_DIR"
EVENT_LOG = HERE / "events.jsonl"
EVENT_LOG_MAX_BYTES = 1_000_000
STATE_DIR = Path(tempfile.gettempdir()) / "primer_dsh_stop"

# One forced continuation is enough: the gate blocks once, and the next Stop is told to let go.
MAX_STOP_BLOCKS = 1

BASH_TOOL_NAMES = {"bash"}
FILE_TOOL_NAMES = {"write", "edit", "multiedit"}


def repo_root() -> Path:
    """The checkout whose scripts run: this one, or the folder a test names."""
    override = os.environ.get(REPO_ROOT_VARIABLE, "").strip()

    if override:
        return Path(override).expanduser().resolve()

    return HERE.parents[1]


def hooks_dir() -> Path:
    """The folder that holds the repository's hook scripts."""
    return repo_root() / "tools" / "claude_hooks"


def read_event() -> dict[str, Any]:
    """Read the JSON the bridge sends on stdin; an empty or broken input gives {}."""
    try:
        event = json.load(sys.stdin)

    except (json.JSONDecodeError, OSError):
        return {}

    return event if isinstance(event, dict) else {}


def target_script(event: dict[str, Any]) -> Path | None:
    """The script this event belongs to, or None when nothing should run."""
    event_name = event.get("hook_event_name")
    tool_name = str(event.get("tool_name") or "").lower()

    if event_name == "SessionStart":
        return hooks_dir() / "session_snapshot.py"

    if event_name == "PreToolUse" and tool_name in FILE_TOOL_NAMES:
        return hooks_dir() / "pre_write.py"

    if event_name == "PostToolUse" and tool_name in FILE_TOOL_NAMES:
        return hooks_dir() / "post_write.py"

    if event_name == "Stop":
        return hooks_dir() / "stop_gate.py"

    return None


def run_script(script_path: Path, event: dict[str, Any]) -> tuple[int, str, str]:
    """Run one script with the event on stdin; returns its exit code and both streams."""
    try:
        done = subprocess.run(
            [sys.executable, str(script_path)],
            input=json.dumps(event),
            text=True,
            cwd=str(repo_root()),
            capture_output=True,
        )

    except OSError as error:
        return 1, "", f"dispatch: could not run {script_path.name}: {error}"

    return done.returncode, done.stdout or "", done.stderr or ""


def output_blocks(exit_code: int, stdout: str) -> bool:
    """True when the script asked for a block: exit code 2, or a JSON decision of `block`."""
    if exit_code == 2:
        return True

    try:
        payload = json.loads(stdout)

    except (json.JSONDecodeError, TypeError):
        return False

    return isinstance(payload, dict) and payload.get("decision") == "block"


def safe_session_id(session_id: str) -> str:
    """A session id safe to put in a file name."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", session_id or "unknown")

    return cleaned[:64] or "unknown"


def state_directory() -> Path:
    """Where the Stop counter lives: the hooks' own state folder when one is configured."""
    override = os.environ.get(STATE_DIR_VARIABLE, "").strip()

    return Path(override).expanduser() if override else STATE_DIR


def stop_counter_path(session_id: str) -> Path:
    """The file that counts this session's consecutive Stop blocks."""
    return state_directory() / f"{safe_session_id(session_id)}.blocks"


def read_stop_blocks(session_id: str) -> int:
    """How many times this session's Stop gate has blocked in a row; an unreadable count is zero."""
    try:
        return int(stop_counter_path(session_id).read_text(encoding="utf-8").strip() or "0")

    except (OSError, ValueError):
        return 0


def write_stop_blocks(session_id: str, count: int) -> None:
    """Store the new consecutive-block count; zero removes the file."""
    path = stop_counter_path(session_id)

    try:
        if count <= 0:
            path.unlink(missing_ok=True)

            return

        state_directory().mkdir(parents=True, exist_ok=True)
        path.write_text(str(count), encoding="utf-8")

    except OSError:
        return


def log_event(event: dict[str, Any], exit_code: int, blocked: bool) -> None:
    """Append one line describing the event, rotating the file when it grows past its cap."""
    try:
        if EVENT_LOG.exists() and EVENT_LOG.stat().st_size > EVENT_LOG_MAX_BYTES:
            EVENT_LOG.unlink(missing_ok=True)

        line = {
            "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "event": event.get("hook_event_name"),
            "tool": event.get("tool_name"),
            "cwd": event.get("cwd"),
            "exit": exit_code,
            "blocked": blocked,
        }

        with EVENT_LOG.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(line) + "\n")

    except OSError:
        return


def next_block_count(current: int, blocked: bool, forced: bool, stdout: str) -> int:
    """The counter after one Stop: a block adds, a forced warning holds, a pass resets."""
    if blocked:
        return current + 1

    if forced and bool(stdout.strip()):
        return max(current, MAX_STOP_BLOCKS)

    return 0


def main() -> int:
    """Route the event, cap the Stop blocks, and pass the script's own decision through."""
    event = read_event()
    script_path = target_script(event)

    exit_code = 0
    stdout = ""
    blocked = False

    forced = False
    session_id = str(event.get("session_id") or "")
    is_stop = event.get("hook_event_name") == "Stop"

    if script_path is not None:
        if is_stop and read_stop_blocks(session_id) >= MAX_STOP_BLOCKS:
            forced = True
            event["stop_hook_active"] = True
            sys.stderr.write(
                "dispatch: the Stop gate blocked once already; letting this turn end.\n"
            )

        exit_code, stdout, stderr = run_script(script_path, event)
        sys.stdout.write(stdout)
        sys.stderr.write(stderr)
        blocked = output_blocks(exit_code, stdout)

        if is_stop:
            write_stop_blocks(
                session_id,
                next_block_count(
                    read_stop_blocks(session_id), blocked, forced, stdout
                ),
            )

    log_event(event, exit_code, blocked)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
