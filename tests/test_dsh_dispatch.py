"""The DSH dispatcher: routing, block detection, and the Stop cap the bridge cannot provide."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(REPO_ROOT / "tools" / "dsh_hooks"))

import dispatch  # noqa: E402


def test_a_session_start_takes_the_snapshot() -> None:
    script_name = dispatch.target_script({"hook_event_name": "SessionStart"}).name

    assert script_name == "session_snapshot.py"


def test_a_file_write_is_routed_to_the_write_hooks() -> None:
    before = dispatch.target_script(
        {"hook_event_name": "PreToolUse", "tool_name": "write"}
    )
    after = dispatch.target_script(
        {"hook_event_name": "PostToolUse", "tool_name": "edit"}
    )

    assert before.name == "pre_write.py"
    assert after.name == "post_write.py"


def test_bash_has_no_script() -> None:
    event = {"hook_event_name": "PreToolUse", "tool_name": "bash"}

    assert dispatch.target_script(event) is None


def test_a_stop_runs_the_gate() -> None:
    assert dispatch.target_script({"hook_event_name": "Stop"}).name == "stop_gate.py"


def test_a_block_is_recognised_by_exit_code_or_decision() -> None:
    assert dispatch.output_blocks(2, "")
    assert dispatch.output_blocks(0, '{"decision": "block", "reason": "no"}')
    assert not dispatch.output_blocks(0, "")
    assert not dispatch.output_blocks(0, "plain output")


def test_the_cap_resets_only_when_the_gate_passes() -> None:
    blocked = dispatch.next_block_count(0, True, False, '{"decision": "block"}')
    still_forced = dispatch.next_block_count(
        1, False, True, '{"systemMessage": "still failing"}'
    )
    passed_after_being_forced = dispatch.next_block_count(1, False, True, "")
    passed_normally = dispatch.next_block_count(1, False, False, "")

    assert blocked == 1
    assert still_forced == 1
    assert passed_after_being_forced == 0
    assert passed_normally == 0
