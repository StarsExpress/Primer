"""The repository's hooks: a whole-file write is refused, an edit is checked, the gate blocks once."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from tools import install_claude_hooks

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOKS_DIR = REPO_ROOT / "tools" / "claude_hooks"

sys.path.insert(0, str(HOOKS_DIR))

import hook_common  # noqa: E402
import stop_gate  # noqa: E402

BAD_MODULE = '"""Bad."""\nFORBIDDEN = 1\n'
CLEAN_MODULE = '"""A module."""\n'

FAKE_BLUSHER = '''
import sys
from pathlib import Path

arguments = sys.argv[1:]

if "--content" in arguments:
    content = sys.stdin.read()
else:
    content = Path(arguments[-1]).read_text(encoding="utf-8")

if "FORBIDDEN" in content:
    print("sample.py:1:1: [style:fake] forbidden marker")
    raise SystemExit(1)

print("blusher: clean, 1 file(s) checked")
'''


def environment(tmp_path: Path, fake: Path | None = None) -> dict[str, str]:
    """The environment that points the hooks at a temporary repository and state folder."""
    variables = {
        **os.environ,
        "PRIMER_HOOK_REPO_ROOT": str(tmp_path),
        "PRIMER_HOOK_STATE_DIR": str(tmp_path / "state"),
    }

    if fake is not None:
        existing = variables.get("PYTHONPATH", "")
        variables["PYTHONPATH"] = str(fake) + (
            os.pathsep + existing if existing else ""
        )

    return variables


def fake_blusher(tmp_path: Path) -> Path:
    """A stand-in Blusher package: exit 1 when the content carries a forbidden marker."""
    root = tmp_path / "fake_blusher"
    package = root / "blusher"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "__main__.py").write_text(FAKE_BLUSHER, encoding="utf-8")

    return root


def run_hook(
    script_name: str, event: dict, variables: dict[str, str]
) -> subprocess.CompletedProcess:
    """Run one hook script with the event on stdin."""
    return subprocess.run(
        [sys.executable, str(HOOKS_DIR / script_name)],
        input=json.dumps(event),
        text=True,
        capture_output=True,
        env=variables,
    )


def write_event(path: Path, content: str, event_name: str = "PreToolUse") -> dict:
    """A hook event for writing one file with the whole content."""
    return {
        "hook_event_name": event_name,
        "session_id": "s1",
        "cwd": str(path.parent),
        "tool_name": "Write",
        "tool_input": {"file_path": str(path), "content": content},
    }


def test_a_whole_file_write_with_a_new_violation_is_refused(tmp_path: Path) -> None:
    target = tmp_path / "bad.py"
    result = run_hook(
        "pre_write.py",
        write_event(target, BAD_MODULE),
        environment(tmp_path, fake_blusher(tmp_path)),
    )

    assert result.returncode == 2
    assert "forbidden marker" in result.stderr


def test_a_clean_whole_file_write_is_allowed(tmp_path: Path) -> None:
    target = tmp_path / "clean.py"
    result = run_hook(
        "pre_write.py",
        write_event(target, CLEAN_MODULE),
        environment(tmp_path, fake_blusher(tmp_path)),
    )

    assert result.returncode == 0
    assert result.stderr == ""


def test_a_write_outside_the_repository_is_ignored(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside.py"
    result = run_hook(
        "pre_write.py", write_event(outside, BAD_MODULE), environment(tmp_path)
    )

    assert result.returncode == 0
    assert result.stdout == ""


def test_an_edit_is_checked_after_it_lands(tmp_path: Path) -> None:
    target = tmp_path / "bad.py"
    target.write_text(BAD_MODULE, encoding="utf-8")
    event = write_event(target, "", "PostToolUse")
    result = run_hook(
        "post_write.py", event, environment(tmp_path, fake_blusher(tmp_path))
    )

    assert result.returncode == 2
    assert "forbidden marker" in result.stderr


def test_post_write_notes_the_path_for_the_stop_gate(tmp_path: Path) -> None:
    target = tmp_path / "README.md"
    target.write_text("text\n", encoding="utf-8")
    event = write_event(target, "", "PostToolUse")

    run_hook("post_write.py", event, environment(tmp_path))

    assert (tmp_path / "state" / "s1.changed").read_text(encoding="utf-8") == (
        "README.md\n"
    )


def test_paths_outside_the_repository_do_not_concern_it(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("PRIMER_HOOK_REPO_ROOT", str(tmp_path))

    assert hook_common.is_under_repo(tmp_path / "module.py")
    assert not hook_common.is_under_repo(tmp_path.parent / "module.py")


def test_the_snapshot_notices_a_change_made_through_bash(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("PRIMER_HOOK_REPO_ROOT", str(tmp_path))
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "state"))
    target = tmp_path / "module.py"
    target.write_text(CLEAN_MODULE, encoding="utf-8")
    hook_common.take_snapshot("s1")

    target.write_text(CLEAN_MODULE + "\n\nVALUE = 1\n", encoding="utf-8")

    assert hook_common.changed_since_snapshot("s1") == ["module.py"]


def failing_checks() -> str:
    """A JSON check list whose only check always fails."""
    check = {
        "name": "always fails",
        "command": [sys.executable, "-c", "raise SystemExit(1)"],
    }

    return json.dumps([check])


def skipped_checks() -> str:
    """A JSON check list whose only check cannot run: its probe fails."""
    check = {
        "name": "not installed",
        "command": [sys.executable, "-c", "raise SystemExit(0)"],
        "probe": [sys.executable, "-c", "raise SystemExit(1)"],
    }

    return json.dumps([check])


def passing_checks() -> str:
    """A JSON check list whose only check always passes."""
    check = {
        "name": "always passes",
        "command": [sys.executable, "-c", "raise SystemExit(0)"],
    }

    return json.dumps([check])


def marker(tmp_path: Path) -> Path:
    """The marker a session leaves for the Stop gate."""
    path = tmp_path / "state" / "s1.changed"
    path.parent.mkdir(parents=True, exist_ok=True)

    return path


def stop_event(tmp_path: Path, **extra: object) -> dict:
    """A Stop event for a session that works in the temporary repository."""
    return {
        "hook_event_name": "Stop",
        "session_id": "s1",
        "cwd": str(tmp_path),
        **extra,
    }


def test_the_gate_blocks_once_then_only_warns(tmp_path: Path) -> None:
    marker(tmp_path).write_text("bad.py\n", encoding="utf-8")
    variables = {**environment(tmp_path), "PRIMER_HOOK_CHECKS": failing_checks()}

    first = run_hook("stop_gate.py", stop_event(tmp_path), variables)
    decision = json.loads(first.stdout)

    assert decision["decision"] == "block"
    assert "always fails" in decision["reason"]

    second = run_hook(
        "stop_gate.py", stop_event(tmp_path, stop_hook_active=True), variables
    )
    warning = json.loads(second.stdout)

    assert "systemMessage" in warning
    assert "decision" not in warning


def test_a_passing_gate_clears_the_marker(tmp_path: Path) -> None:
    marker(tmp_path).write_text("good.py\n", encoding="utf-8")
    variables = {**environment(tmp_path), "PRIMER_HOOK_CHECKS": passing_checks()}

    result = run_hook("stop_gate.py", stop_event(tmp_path), variables)

    assert result.stdout == ""
    assert not marker(tmp_path).exists()


def test_the_gate_does_nothing_when_the_session_changed_nothing(tmp_path: Path) -> None:
    result = run_hook("stop_gate.py", stop_event(tmp_path), environment(tmp_path))

    assert result.stdout == ""


def test_a_check_that_could_not_run_warns_and_does_not_block(tmp_path: Path) -> None:
    marker(tmp_path).write_text("module.py\n", encoding="utf-8")
    variables = {**environment(tmp_path), "PRIMER_HOOK_CHECKS": skipped_checks()}

    result = run_hook("stop_gate.py", stop_event(tmp_path), variables)
    warning = json.loads(result.stdout)

    assert "systemMessage" in warning
    assert "did not run" in warning["systemMessage"]
    assert "decision" not in warning
    assert not marker(tmp_path).exists()


def test_the_default_checks_run_blusher_before_the_tests() -> None:
    checks = stop_gate.default_checks()

    assert checks[0]["name"] == "blusher check ."
    assert "import blusher" in " ".join(checks[0]["probe"])
    assert checks[1]["name"] == "pytest -q"


def test_the_installer_keeps_foreign_hooks_and_is_idempotent(
    tmp_path: Path, monkeypatch
) -> None:
    settings_path = tmp_path / "settings.json"
    foreign = {"type": "command", "command": "somebody-else"}
    settings_path.write_text(
        json.dumps({"hooks": {"Stop": [{"hooks": [foreign]}]}}), encoding="utf-8"
    )
    monkeypatch.setattr(
        sys, "argv", ["install_claude_hooks", "--settings-path", str(settings_path)]
    )

    install_claude_hooks.main()
    installed = settings_path.read_text(encoding="utf-8")
    install_claude_hooks.main()

    assert settings_path.read_text(encoding="utf-8") == installed
    assert "somebody-else" in installed
    assert "stop_gate.py" in installed


def test_removing_takes_only_our_entries_out(tmp_path: Path, monkeypatch) -> None:
    settings_path = tmp_path / "settings.json"
    foreign = {"type": "command", "command": "somebody-else"}
    settings_path.write_text(
        json.dumps({"hooks": {"Stop": [{"hooks": [foreign]}]}}), encoding="utf-8"
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["install_claude_hooks", "--settings-path", str(settings_path)],
    )
    install_claude_hooks.main()

    monkeypatch.setattr(
        sys,
        "argv",
        ["install_claude_hooks", "--settings-path", str(settings_path), "--remove"],
    )
    install_claude_hooks.main()
    settings = json.loads(settings_path.read_text(encoding="utf-8"))

    assert settings["hooks"]["Stop"] == [{"hooks": [foreign]}]


def test_installed_commands_carry_the_marker(tmp_path: Path, monkeypatch) -> None:
    """Every command names the installer, so a checkout that moves is still recognised."""
    settings_path = tmp_path / "settings.json"
    monkeypatch.setattr(
        sys, "argv", ["install_claude_hooks", "--settings-path", str(settings_path)]
    )

    install_claude_hooks.main()
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    commands = [
        hook["command"]
        for groups in settings["hooks"].values()
        for group in groups
        for hook in group["hooks"]
    ]

    assert commands
    assert all(install_claude_hooks.INSTALL_MARKER in command for command in commands)


def test_removing_finds_an_entry_from_a_moved_checkout(
    tmp_path: Path, monkeypatch
) -> None:
    """The marker, not the path, is what makes an entry ours."""
    settings_path = tmp_path / "settings.json"
    foreign = {"type": "command", "command": "somebody-else"}
    moved = {
        "type": "command",
        "command": (
            "/old/python /old/checkout/tools/claude_hooks/pre_write.py"
            f" {install_claude_hooks.INSTALL_MARKER}"
        ),
    }
    settings_path.write_text(
        json.dumps({"hooks": {"PreToolUse": [{"hooks": [moved, foreign]}]}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["install_claude_hooks", "--settings-path", str(settings_path), "--remove"],
    )

    install_claude_hooks.main()
    settings = json.loads(settings_path.read_text(encoding="utf-8"))

    assert settings["hooks"]["PreToolUse"] == [{"hooks": [foreign]}]
