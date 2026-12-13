"""Shared helpers for Primer's own Claude Code hooks.

Every script in this folder is registered in the user-level Claude Code settings by
`tools/install_claude_hooks.py`, so it fires in every project on the computer, and the DSH bundle in
`tools/dsh_hooks/` runs the same scripts through the Claude Code bridge. The helpers below find this
checkout from a script's own location, decide whether an action concerns Primer at all, and keep a
per-session note of what the session wrote. An action that does not concern Primer is passed
untouched.

The snapshot helpers exist because `post_write` only sees the write tools: a file changed through
Bash would otherwise leave no trace, and the Stop gate would not run.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, NoReturn

# tools/claude_hooks/hook_common.py -> the checkout that carries the hooks, two folders up.
HOOK_ROOT = Path(__file__).resolve().parents[2]

# Tests point this at a temporary folder; otherwise the notes live in the system temp folder.
STATE_DIR_VARIABLE = "PRIMER_HOOK_STATE_DIR"
DEFAULT_STATE_DIR = Path(tempfile.gettempdir()) / "primer_dev_hooks"

# Tests point this at a temporary repository; otherwise the hooks act on the checkout they live in.
REPO_ROOT_VARIABLE = "PRIMER_HOOK_REPO_ROOT"

# Claude Code's names for the tools that write files; an `Edit` carries only a fragment of one.
FILE_TOOL_NAMES = {"Write", "Edit", "MultiEdit"}
WHOLE_FILE_TOOL_NAMES = {"Write", "write"}

# Never walked: history, editors, virtual environments and the caches the checks themselves create.
SKIPPED_DIRECTORY_NAMES = {
    ".git",
    ".idea",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".venv",
    ".vscode",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "venv",
}


def repo_root() -> Path:
    """The repository a hook acts on: this checkout, or the folder a test names."""
    override = os.environ.get(REPO_ROOT_VARIABLE, "").strip()

    if override:
        return Path(override).expanduser().resolve()

    return HOOK_ROOT


def read_event() -> dict[str, Any]:
    """Read the JSON the hook runner sends on stdin; an empty or broken input gives {}."""
    try:
        event = json.load(sys.stdin)

    except (json.JSONDecodeError, OSError):
        return {}

    return event if isinstance(event, dict) else {}


def resolve_path(path_text: str, working_directory: str) -> Path:
    """Turn a path from a tool call into an absolute one, relative paths starting at the cwd."""
    path = Path(path_text).expanduser()

    if not path.is_absolute():
        path = Path(working_directory or ".") / path

    return path.resolve()


def is_under_repo(path: Path) -> bool:
    """True when the path is the repository root or anything inside it."""
    root = repo_root()

    return path == root or root in path.parents


def relative_to_repo(path: Path) -> str:
    """The path as the repository sees it; a path outside the repository keeps its own form."""
    try:
        return path.relative_to(repo_root()).as_posix()

    except ValueError:
        return path.as_posix()


def file_path_of(event: dict[str, Any]) -> Path | None:
    """The absolute file a write tool targets, or None when the call names none."""
    file_path_text = (event.get("tool_input") or {}).get("file_path")

    if not file_path_text:
        return None

    return resolve_path(file_path_text, event.get("cwd") or "")


def command_concerns_repo(command: str, working_directory: str) -> bool:
    """True when a Bash call works in the repository, or names it by absolute path or folder name."""
    if working_directory and is_under_repo(resolve_path(working_directory, "")):
        return True

    root = repo_root()

    return str(root) in command or re.search(
        rf"\b{re.escape(root.name)}\b", command
    ) is not None


def session_concerns_repo(working_directory: str) -> bool:
    """True when the session starts in the repository, inside it, or in the folder directly above it."""
    if not working_directory:
        return False

    start_path = resolve_path(working_directory, "")
    root = repo_root()

    return is_under_repo(start_path) or start_path == root.parent


def safe_session_id(session_id: str) -> str:
    """A session id safe to put in a file name."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", session_id or "unknown")

    return cleaned[:64] or "unknown"


def state_directory() -> Path:
    """Where the session notes and snapshots live, never inside the repository."""
    override = os.environ.get(STATE_DIR_VARIABLE, "").strip()

    return Path(override).expanduser() if override else DEFAULT_STATE_DIR


def marker_path(session_id: str) -> Path:
    """The file that says the repository changed during this session, and which paths changed."""
    return state_directory() / f"{safe_session_id(session_id)}.changed"


def snapshot_path(session_id: str) -> Path:
    """The file that holds the repository as it was when the session started."""
    return state_directory() / f"{safe_session_id(session_id)}.snapshot.json"


def scan_files(root: Path) -> dict[str, list[int]]:
    """Every file that counts under the root, keyed by its repository-relative path, as size and mtime."""
    entries: dict[str, list[int]] = {}
    state_root = state_directory().resolve()

    for directory_path, directory_names, file_names in os.walk(root):
        # Pruning the list in place is how os.walk is told not to enter a folder. The state folder is
        # left out because a test, or a user, may put it inside the repository; it is never a change.
        directory_names[:] = [
            name
            for name in directory_names
            if name not in SKIPPED_DIRECTORY_NAMES
            and (Path(directory_path) / name).resolve() != state_root
        ]

        for file_name in file_names:
            file_path = Path(directory_path) / file_name

            try:
                stat_result = file_path.stat()
                relative_path = file_path.relative_to(root).as_posix()

            except (OSError, ValueError):
                continue

            entries[relative_path] = [stat_result.st_size, stat_result.st_mtime_ns]

    return entries


def take_snapshot(session_id: str) -> None:
    """Store the repository as it is now, replacing any earlier snapshot of this session."""
    path = snapshot_path(session_id)
    temporary_path = path.with_name(path.name + ".tmp")

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path.write_text(
            json.dumps(scan_files(repo_root())), encoding="utf-8"
        )
        temporary_path.replace(path)

    except OSError:
        return


def read_snapshot(session_id: str) -> dict[str, list[int]] | None:
    """The snapshot of this session, or None when none was taken or it cannot be read."""
    try:
        snapshot = json.loads(snapshot_path(session_id).read_text(encoding="utf-8"))

    except (OSError, json.JSONDecodeError):
        return None

    return snapshot if isinstance(snapshot, dict) else None


def changed_since_snapshot(session_id: str) -> list[str]:
    """The paths added, changed or removed since the snapshot, sorted; empty when there is no snapshot."""
    snapshot = read_snapshot(session_id)

    if snapshot is None:
        return []

    current = scan_files(repo_root())

    return sorted(
        relative_path
        for relative_path in set(snapshot) | set(current)
        if snapshot.get(relative_path) != current.get(relative_path)
    )


def record_written_path(marker: Path, file_path: Path) -> None:
    """Note in the marker file that this path was written; the marker is created if it is not there yet."""
    line = relative_to_repo(file_path)

    try:
        marker.parent.mkdir(parents=True, exist_ok=True)

        with marker.open("a", encoding="utf-8") as marker_file:
            marker_file.write(line + "\n")

    except OSError:
        return


def read_written_paths(marker: Path) -> list[str]:
    """The paths noted in the marker file; an empty or missing marker gives an empty list."""
    try:
        text = marker.read_text(encoding="utf-8")

    except OSError:
        return []

    return [line.strip() for line in text.splitlines() if line.strip()]


def block(reason: str) -> NoReturn:
    """Refuse the action: exit code 2 sends the reason back to the model."""
    print(reason, file=sys.stderr)

    raise SystemExit(2)
