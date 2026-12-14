"""PreToolUse hook on Write: refuse a Python file that would add an appearance finding.

A `Write` carries the whole file, so its content is judged before it lands, and the model gets the
findings back instead of a file to repair afterwards. An `Edit` carries only a fragment, which no
whole-file rule can judge, so that write is checked after it lands (`post_write.py`).

The checker is Blusher, pinned in `requirements-dev.txt`. When the hook's interpreter does not have it,
the write is allowed: a missing development tool is not a defect in the file, and the Stop gate
reports it.
"""

from __future__ import annotations

import appearance
from hook_common import (
    WHOLE_FILE_TOOL_NAMES,
    block,
    file_path_of,
    is_under_repo,
    read_event,
    relative_to_repo,
    repo_root,
)


def main() -> None:
    """Check a whole-file write before it lands; refuse it when Blusher finds something."""
    event = read_event()
    file_path = file_path_of(event)

    if file_path is None or not is_under_repo(file_path):
        return

    if file_path.suffix != ".py":
        return

    if (event.get("tool_name") or "") not in WHOLE_FILE_TOOL_NAMES:
        return

    content = (event.get("tool_input") or {}).get("content")

    if not isinstance(content, str):
        return

    if not appearance.available():
        return

    done = appearance.run(
        ["--content", "--path", relative_to_repo(file_path)],
        content=content,
        cwd=repo_root(),
    )

    if done is None or done.returncode == 0 or done.returncode == 2:
        return

    block(
        "Primer's appearance check refused this write. Fix the code:\n"
        + appearance.findings(done)
    )


if __name__ == "__main__":
    main()
