"""PostToolUse hook on Write and Edit: note the write, then check the file's appearance.

The note is what makes the Stop gate run at all: a session that only read files costs nothing. The
check reads the file as it now sits on disk, so it also covers an `Edit`, which `pre_write.py` cannot
judge from a fragment. Blusher is a development dependency; when it is missing the write is noted and
allowed, and the Stop gate reports the missing checker.
"""

from __future__ import annotations

import appearance
from hook_common import (
    block,
    file_path_of,
    is_under_repo,
    marker_path,
    read_event,
    record_written_path,
    relative_to_repo,
    repo_root,
)


def main() -> None:
    """Note the write for the Stop gate, then refuse a Python file with an appearance finding."""
    event = read_event()
    file_path = file_path_of(event)

    if file_path is None or not is_under_repo(file_path):
        return

    if not file_path.is_file():
        return

    record_written_path(marker_path(event.get("session_id") or ""), file_path)

    if file_path.suffix != ".py":
        return

    if not appearance.available():
        return

    done = appearance.run([relative_to_repo(file_path)], cwd=repo_root())

    if done is None or done.returncode == 0 or done.returncode == 2:
        return

    block(
        "Primer's appearance check found something after this write. Fix the code:\n"
        + appearance.findings(done)
    )


if __name__ == "__main__":
    main()
