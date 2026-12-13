"""PostToolUse hook on Write and Edit: note the write, then check the file's style.

The note is what makes the Stop gate run at all: a session that only read files costs nothing. The
style check reads the file as it now sits on disk, so it also covers an `Edit`, which `pre_write.py`
cannot judge from a fragment. The baseline keeps the old violations quiet; only a new one is
reported back to the model.
"""

from __future__ import annotations

import sys

from hook_common import (
    HOOK_ROOT,
    block,
    file_path_of,
    is_under_repo,
    marker_path,
    read_event,
    record_written_path,
    repo_root,
)

# The checker lives in the checkout, not next to this script, and the hook may run from any folder.
sys.path.insert(0, str(HOOK_ROOT))

from tools import check_code_style  # noqa: E402


def main() -> None:
    """Note the write for the Stop gate, then refuse a Python file that adds a style violation."""
    event = read_event()
    file_path = file_path_of(event)

    if file_path is None or not is_under_repo(file_path):
        return

    if not file_path.is_file():
        return

    # A write the pre-hook refused still reaches this hook, and left no file behind: nothing changed.
    record_written_path(marker_path(event.get("session_id") or ""), file_path)

    if file_path.suffix != ".py":
        return

    violations = check_code_style.check_files([file_path], root=repo_root())
    new_violations, _ = check_code_style.split_by_baseline(
        violations, check_code_style.load_baseline()
    )

    if not new_violations:
        return

    listing = "\n".join(violation.render() for violation in new_violations)
    block(
        "Primer's style check found new violations after this write. Fix the code; the baseline "
        f"is not the place for them:\n{listing}"
    )


if __name__ == "__main__":
    main()
