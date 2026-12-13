"""PreToolUse hook on Write: refuse a Python file that would add a code-style violation.

A `Write` carries the whole file, so its content is judged before it lands, and the model gets the
violations back instead of a file to repair afterwards. An `Edit` carries only a fragment, which no
whole-file rule can judge, so that write is checked after it lands (`post_write.py`).

A write to `tools/code_style_baseline.json` is put to the owner as a question: the baseline may only
move through `--update-baseline`, and only when the owner asks for it.
"""

from __future__ import annotations

import json
import sys

from hook_common import (
    HOOK_ROOT,
    WHOLE_FILE_TOOL_NAMES,
    block,
    file_path_of,
    is_under_repo,
    read_event,
    relative_to_repo,
)

# The checker lives in the checkout, not next to this script, and the hook may run from any folder.
sys.path.insert(0, str(HOOK_ROOT))

from tools import check_code_style  # noqa: E402

BASELINE_NAME = "code_style_baseline.json"
BASELINE_ASK_REASON = (
    "This writes tools/code_style_baseline.json, which records the violations already accepted. "
    "The file may only move through `python -m tools.check_code_style --update-baseline`, and only "
    "when the owner asks for it, so that the list keeps shrinking."
)


def main() -> None:
    """Check a whole-file write before it lands; refuse it when the file adds a new violation."""
    event = read_event()
    file_path = file_path_of(event)

    if file_path is None or not is_under_repo(file_path):
        return

    if file_path.name == BASELINE_NAME:
        decision = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "ask",
                "permissionDecisionReason": BASELINE_ASK_REASON,
            }
        }
        print(json.dumps(decision))

        return

    if file_path.suffix != ".py":
        return

    if (event.get("tool_name") or "") not in WHOLE_FILE_TOOL_NAMES:
        return

    content = (event.get("tool_input") or {}).get("content")

    if not isinstance(content, str):
        return

    violations = check_code_style.check_source(content, relative_to_repo(file_path))
    new_violations, _ = check_code_style.split_by_baseline(
        violations, check_code_style.load_baseline()
    )

    if not new_violations:
        return

    listing = "\n".join(violation.render() for violation in new_violations)
    block(
        "Primer's style check refused this write. Fix the code; the baseline is not the place "
        f"for it:\n{listing}"
    )


if __name__ == "__main__":
    main()
