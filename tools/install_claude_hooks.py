"""Register Primer's own Claude Code hooks in the user-level settings, or remove them.

Dev-only tool: the hook scripts live in `tools/claude_hooks/` and stay the source of truth; this
writes only pointers (the Python to use plus an absolute script path) into `~/.claude/settings.json`,
so the hooks fire in every directory on the computer, and each script decides for itself whether the
action concerns Primer.

It touches only its own entries, so other hooks in the file are kept, and running it twice changes
nothing the second time. Every command it writes ends with `--primer-hook`, which names the installer
rather than the directory it ran from, so `--remove` still finds the entries after the checkout has
been moved or renamed.

Usage (from the repository root, with the Python that runs pytest):
    python -m tools.install_claude_hooks
    python -m tools.install_claude_hooks --remove
    python -m tools.install_claude_hooks --settings-path /tmp/settings.json
"""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path
from typing import Any

HOOKS_DIR = Path(__file__).resolve().parent / "claude_hooks"
DEFAULT_SETTINGS_PATH = Path.home() / ".claude" / "settings.json"

# Written at the end of every command, and what `is_ours` looks for first. The hook scripts ignore
# their arguments, so the flag costs nothing at run time; it is what survives a move, because a path
# does not.
INSTALL_MARKER = "--primer-hook"

# (event, matcher or None, script, timeout in seconds). The gate runs the tests, so it gets the longest.
HOOK_DEFINITIONS: list[tuple[str, str | None, str, int]] = [
    ("SessionStart", "startup|resume|clear", "session_snapshot.py", 30),
    ("PreToolUse", "Write|Edit|MultiEdit", "pre_write.py", 30),
    ("PostToolUse", "Write|Edit|MultiEdit", "post_write.py", 180),
    ("Stop", None, "stop_gate.py", 600),
]


def load_settings(settings_path: Path) -> dict[str, Any]:
    """The settings as a dict; a missing file is an empty one, a broken file stops the run unchanged."""
    if not settings_path.exists():
        return {}

    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8") or "{}")

    except json.JSONDecodeError as error:
        raise SystemExit(
            f"{settings_path} is not valid JSON ({error}); nothing was changed."
        )

    if not isinstance(settings, dict):
        raise SystemExit(f"{settings_path} is not a JSON object; nothing was changed.")

    return settings


def is_ours(hook: dict[str, Any]) -> bool:
    """True for a hook entry this installer wrote, whichever checkout it came from.

    The marker is checked first, because a moved checkout no longer contains this path; the path check
    keeps an install written before the marker removable.
    """
    command = str(hook.get("command") or "")

    return INSTALL_MARKER in command or str(HOOKS_DIR) in command


def remove_hooks(settings: dict[str, Any]) -> dict[str, Any]:
    """Drop this repository's hook entries; groups, events and the hooks key go when they end up empty."""
    kept_events: dict[str, list[Any]] = {}

    for event_name, groups in (settings.get("hooks") or {}).items():
        kept_groups = []

        for group in groups:
            kept_hooks = [hook for hook in group.get("hooks", []) if not is_ours(hook)]

            if kept_hooks:
                kept_groups.append({**group, "hooks": kept_hooks})

        if kept_groups:
            kept_events[event_name] = kept_groups

    result = {
        key: value for key, value in settings.items() if key != "hooks"
    }

    if kept_events:
        result["hooks"] = kept_events

    return result


def install_hooks(settings: dict[str, Any], python_path: str) -> dict[str, Any]:
    """Remove any earlier entries of ours, then add one group per hook definition."""
    result = remove_hooks(settings)
    events = result.setdefault("hooks", {})

    for event_name, matcher, script_name, timeout_seconds in HOOK_DEFINITIONS:
        command = (
            f"{shlex.quote(python_path)} {shlex.quote(str(HOOKS_DIR / script_name))}"
            f" {INSTALL_MARKER}"
        )
        group: dict[str, Any] = {
            "hooks": [
                {"type": "command", "command": command, "timeout": timeout_seconds}
            ]
        }

        if matcher:
            group = {"matcher": matcher, **group}

        events.setdefault(event_name, []).append(group)

    return result


def main() -> None:
    """Write the settings file; prints which one was touched."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--remove",
        action="store_true",
        help="Remove the hooks instead of installing them.",
    )
    parser.add_argument("--settings-path", type=Path, default=DEFAULT_SETTINGS_PATH)
    parser.add_argument(
        "--python-path", default=sys.executable, help="Python that runs the hooks."
    )
    options = parser.parse_args()

    settings = load_settings(options.settings_path)

    if options.remove:
        updated_settings = remove_hooks(settings)

    else:
        updated_settings = install_hooks(settings, options.python_path)

    options.settings_path.parent.mkdir(parents=True, exist_ok=True)
    options.settings_path.write_text(
        json.dumps(updated_settings, indent=2) + "\n", encoding="utf-8"
    )

    action = "removed from" if options.remove else "written to"
    print(f"Primer hooks {action} {options.settings_path}")


if __name__ == "__main__":
    main()
