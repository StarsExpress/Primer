"""SessionStart hook (matchers `startup`, `resume` and `clear`): snapshot the repository.

`post_write` only sees the write tools, so a file changed through Bash (`sed -i`, a redirect, a
script) would go unnoticed and the Stop gate would not run. This stores the size and modification
time of every file that counts, and the Stop gate later lists what differs from it.

It never runs after a compaction: the session goes on, and its snapshot must stay where it is. It
prints nothing, and it does nothing when the session starts outside the repository.
"""

from __future__ import annotations

from hook_common import read_event, session_concerns_repo, take_snapshot


def main() -> None:
    """Take the snapshot when the session starts in, or next to, the repository."""
    event = read_event()

    if not session_concerns_repo(event.get("cwd") or ""):
        return

    take_snapshot(event.get("session_id") or "")


if __name__ == "__main__":
    main()
