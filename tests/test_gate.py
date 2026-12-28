"""`primer gate`: the Stop-hook command each project registers for itself (decision D8)."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path

import pytest
from helpers import make_project, write_policy

from primer.cli import main
from primer.build import build
from primer.gate import (
    MAX_BLOCKS_PER_SESSION,
    Check,
    _failure_hash,
    _fallback_path,
    _state_problem,
    _fingerprint,
    _leak,
    mark,
    marker_path,
    payload_from_stdin,
    run_gate,
    state_directory,
)
from primer.leak import Finding, KIND_CANARY, LeakGuardError
from primer.policy import PolicyError, load_policy

GATE_POLICY = (
    '[delivery]\nid = "G"\nzip = "G.zip"\n\n[gate]\nchecks = ["pytest"]\n'
)


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "state"))
    root = make_project(tmp_path, GATE_POLICY)
    (root / "tests").mkdir()

    return root


def payload_for(root: Path, session: str = "s1", path: str = "") -> dict:
    return {
        "session_id": session,
        "cwd": str(root),
        "hook_event_name": "Stop",
        "tool_input": {"file_path": path or str(root / "x.py")},
    }


def a_failing_test(root: Path) -> None:
    (root / "tests" / "test_sample.py").write_text(
        "def test_no():\n    assert 1 == 2\n", encoding="utf-8"
    )


def a_passing_test(root: Path) -> None:
    (root / "tests" / "test_sample.py").write_text(
        "def test_yes():\n    assert 1 == 1\n", encoding="utf-8"
    )


def gate(payload, root=None) -> tuple[int, list[dict]]:
    emitted: list[dict] = []
    code = run_gate(payload, root, emit=emitted.append)

    return code, emitted


# ---- the marker ----------------------------------------------------------------------------------


def test_mark_writes_one_marker_per_session_and_delivery(project):
    code = mark(payload_for(project, path=str(project / "src" / "a.py")))

    assert code == 0
    policy = load_policy(project)
    path = marker_path(policy, "s1")
    data = json.loads(path.read_text(encoding="utf-8"))

    assert data["session"] == "s1"
    assert data["delivery"] == "G"
    assert data["marked_at"]
    assert data["paths"] == ["src/a.py"]

    mark(payload_for(project, session="s2"))

    assert marker_path(policy, "s2") != path
    assert marker_path(policy, "s2").is_file()


def test_a_hostile_session_id_cannot_escape_the_state_folder(project):
    path = marker_path(load_policy(project), "../../etc/passwd")

    assert path.parent == state_directory()
    assert "/" not in path.name and ".." not in path.name


def test_mark_without_a_policy_says_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "state"))

    assert mark({"session_id": "s", "cwd": str(tmp_path)}) == 0
    assert not (tmp_path / "state").exists()


# ---- Stop: silence when there is nothing to do ----------------------------------------------------


def test_no_policy_is_silent(tmp_path):
    assert gate(payload_for(tmp_path)) == (0, [])


def test_the_first_stop_checks_even_without_a_marker(project):
    a_failing_test(project)

    code, emitted = gate(payload_for(project))

    assert code == 0
    assert emitted[0]["decision"] == "block"


def test_a_second_stop_with_nothing_new_is_silent(project):
    a_passing_test(project)

    assert gate(payload_for(project)) == (0, [])
    assert gate(payload_for(project)) == (0, [])


def test_a_change_made_through_bash_is_noticed(project):
    a_passing_test(project)
    assert gate(payload_for(project)) == (0, [])

    a_failing_test(project)

    code, emitted = gate(payload_for(project))

    assert emitted[0]["decision"] == "block"


def test_the_marker_trigger_keeps_the_old_silence(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "state"))
    policy = GATE_POLICY + 'trigger = "marker"\n'
    root = make_project(tmp_path, policy)
    (root / "tests").mkdir()
    a_failing_test(root)

    assert gate(payload_for(root)) == (0, [])

    mark(payload_for(root))
    code, emitted = gate(payload_for(root))

    assert emitted[0]["decision"] == "block"


def test_the_always_trigger_runs_every_stop(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "state"))
    policy = GATE_POLICY + 'trigger = "always"\n'
    root = make_project(tmp_path, policy)
    (root / "tests").mkdir()
    a_failing_test(root)

    first = gate(payload_for(root))
    second = gate(payload_for(root))

    assert first[1][0]["decision"] == "block"
    assert "systemMessage" in second[1][0]


def test_pytest_with_no_tests_is_a_skip_not_a_failure(project):
    code, emitted = gate(payload_for(project))

    assert code == 0
    assert "no tests collected" in emitted[0]["systemMessage"]


def test_a_broken_policy_is_loud_rather_than_silent(project):
    write_policy(project, GATE_POLICY.replace('"pytest"', '"typo"'))
    mark(payload_for(project))

    code, emitted = gate(payload_for(project))

    assert code == 0
    assert len(emitted) == 1
    assert "policy could not be read" in emitted[0]["systemMessage"]
    assert "typo" in emitted[0]["systemMessage"]


# ---- Stop: a failing check blocks once -----------------------------------------------------------


def test_a_failing_check_blocks_once_then_only_warns(project):
    a_failing_test(project)
    mark(payload_for(project))

    code, first = gate(payload_for(project))

    assert code == 0
    assert first[0]["decision"] == "block"
    assert "pytest" in first[0]["reason"]
    assert "assert 1 == 2" in first[0]["reason"]
    policy = load_policy(project)
    state = json.loads(marker_path(policy, "s1").read_text(encoding="utf-8"))
    assert state["blocked_at"]

    code, second = gate(payload_for(project))

    assert code == 0
    assert "systemMessage" in second[0]
    assert "still failing: pytest" in second[0]["systemMessage"]

    # The marker stays so a session that never fixes the tree cannot loop back into a block.
    assert marker_path(policy, "s1").exists()

    code, third = gate(payload_for(project))

    assert code == 0
    assert third == []

    assert gate(payload_for(project)) == (0, [])


def test_a_passing_run_clears_the_marker_and_says_nothing(project):
    a_passing_test(project)
    mark(payload_for(project))

    assert gate(payload_for(project)) == (0, [])
    assert not marker_path(load_policy(project), "s1").exists()


# ---- Stop: could not run warns, never blocks -----------------------------------------------------


def test_a_check_that_could_not_run_warns_and_does_not_block(project):
    write_policy(
        project, GATE_POLICY.replace('"pytest"', '"leak"')
    )  # no delivery zip has been built.
    mark(payload_for(project))

    code, emitted = gate(payload_for(project))

    assert code == 0
    assert "systemMessage" in emitted[0]
    assert "did not run" in emitted[0]["systemMessage"]
    assert "delivery zip not built" in emitted[0]["systemMessage"]
    assert not marker_path(load_policy(project), "s1").exists()


def test_an_unknown_gate_check_name_is_a_policy_error(project):
    write_policy(project, GATE_POLICY.replace('"pytest"', '"rubocop"'))

    with pytest.raises(PolicyError) as caught:
        load_policy(project)

    assert "gate.checks entry 'rubocop'" in str(caught.value)


# ---- stdin and the command line ------------------------------------------------------------------


def test_unreadable_stdin_is_an_empty_payload(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))

    assert payload_from_stdin() == {}

    monkeypatch.setattr("sys.stdin", io.StringIO("[]"))

    assert payload_from_stdin() == {}


def test_the_command_line_never_prints_anything_but_json(
    project, monkeypatch, capsys
):
    a_passing_test(project)
    hook_input = json.dumps({"session_id": "s1", "cwd": str(project)})

    monkeypatch.setattr("sys.stdin", io.StringIO(hook_input))
    assert main(["gate", "--mark"]) == 0
    assert capsys.readouterr().out == ""

    monkeypatch.setattr("sys.stdin", io.StringIO(hook_input))
    assert main(["gate"]) == 0
    assert capsys.readouterr().out == ""

    monkeypatch.setattr("sys.stdin", io.StringIO("garbage"))

    assert main(["gate"]) == 0
    assert capsys.readouterr().out == ""


def test_the_command_line_prints_one_json_object_when_it_blocks(
    project, monkeypatch, capsys
):
    a_failing_test(project)
    hook_input = json.dumps({"session_id": "s1", "cwd": str(project)})
    monkeypatch.setattr("sys.stdin", io.StringIO(hook_input))
    main(["gate", "--mark"])
    capsys.readouterr()

    monkeypatch.setattr("sys.stdin", io.StringIO(hook_input))

    assert main(["gate"]) == 0

    printed = json.loads(capsys.readouterr().out)

    assert printed["decision"] == "block"


# ---- `primer hooks init` ---------------------------------------------------------------------


def test_hooks_init_writes_the_template_and_a_settings_file(project):
    assert main(["hooks", "init", "--root", str(project)]) == 0

    assert (project / ".primer" / "hooks" / "README.md").is_file()
    assert (project / ".primer" / "hooks" / "settings.snippet.json").is_file()
    settings = json.loads((project / ".claude" / "settings.json").read_text())
    assert set(settings["hooks"]) == {"PostToolUse", "Stop"}
    assert settings["hooks"]["Stop"][0]["hooks"][0]["args"] == [
        "-m",
        "primer",
        "gate",
    ]


def test_hooks_init_never_overwrites_an_existing_settings_file(project):
    settings = project / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text('{"permissions": {"allow": []}}', encoding="utf-8")

    assert main(["hooks", "init", "--root", str(project)]) == 0
    assert json.loads(settings.read_text()) == {"permissions": {"allow": []}}
    assert main(["hooks", "init", "--root", str(project), "--force"]) == 0
    assert json.loads(settings.read_text()) == {"permissions": {"allow": []}}


def test_hooks_init_keeps_edited_template_files_without_force(project, capsys):
    main(["hooks", "init", "--root", str(project)])
    snippet = project / ".primer" / "hooks" / "settings.snippet.json"
    snippet.write_text("mine", encoding="utf-8")

    assert main(["hooks", "init", "--root", str(project)]) == 0
    assert snippet.read_text() == "mine"
    assert "kept existing" in capsys.readouterr().out

    assert main(["hooks", "init", "--root", str(project), "--force"]) == 0
    assert "PostToolUse" in snippet.read_text()


LEAK_POLICY = """[delivery]
id = "G"
zip = "G.zip"

[gate]
checks = ["leak"]
leak_check = "{mode}"
"""


def leak_project(tmp_path: Path, monkeypatch, mode: str) -> Path:
    """A project whose only gate check is the leak guard, in the given mode."""
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "state"))
    root = make_project(tmp_path, LEAK_POLICY.format(mode=mode))
    (root / "private" / "answers.txt").write_text("secret\n", encoding="utf-8")

    return root


def test_leak_check_auto_warns_when_the_delivery_zip_is_missing(tmp_path, monkeypatch):
    root = leak_project(tmp_path, monkeypatch, "auto")
    mark(payload_for(root))

    code, emitted = gate(payload_for(root))

    assert code == 0
    assert "not built" in emitted[0]["systemMessage"]


def test_leak_check_always_fails_when_the_delivery_zip_is_missing(tmp_path, monkeypatch):
    root = leak_project(tmp_path, monkeypatch, "always")
    mark(payload_for(root))

    code, emitted = gate(payload_for(root))

    assert code == 0
    assert emitted[0]["decision"] == "block"
    assert "always" in emitted[0]["reason"]


def test_leak_check_never_skips_the_check(tmp_path, monkeypatch):
    root = leak_project(tmp_path, monkeypatch, "never")
    mark(payload_for(root))

    code, emitted = gate(payload_for(root))

    assert code == 0
    assert "leak: gate.leak_check is never" in emitted[0]["systemMessage"]


def test_a_planted_leak_is_caught_even_when_the_artifact_is_stale(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "state"))
    policy = (
        '[delivery]\nid = "G"\nzip = "G.zip"\n\n'
        '[build]\nsource = "content"\n\n'
        '[leak]\ndetectors = ["canary"]\n\n'
        '[gate]\nchecks = ["leak"]\n'
    )
    root = make_project(tmp_path, policy)
    (root / "content").mkdir()
    (root / "content" / "a.txt").write_text("clean\n", encoding="utf-8")
    (root / "private" / "answers.txt").write_text(
        "LEAK-CANARY:demo-1234\n", encoding="utf-8"
    )

    build(load_policy(root))
    (root / "content" / "answers.txt").write_text(
        "LEAK-CANARY:demo-1234\n", encoding="utf-8"
    )

    code, emitted = gate(payload_for(root))

    assert emitted[0]["decision"] == "block"
    assert "CANARY" in emitted[0]["reason"]


def leak_policy() -> str:
    """A policy whose only check is the leak guard, on a content/ deliverable."""
    return (
        '[delivery]\nid = "G"\nzip = "G.zip"\n\n'
        '[build]\nsource = "content"\n\n'
        '[leak]\ndetectors = ["canary"]\n\n'
        '[gate]\nchecks = ["leak"]\n'
    )


def test_a_symlink_into_private_fails_the_gate(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "state"))
    root = make_project(tmp_path, leak_policy())
    (root / "content").mkdir()
    (root / "content" / "a.txt").write_text("clean\n", encoding="utf-8")
    (root / "private" / "answers.txt").write_text("secret\n", encoding="utf-8")
    (root / "content" / "link.txt").symlink_to(root / "private" / "answers.txt")

    code, emitted = gate(payload_for(root))

    assert emitted[0]["decision"] == "block"
    assert "cannot be packed" in emitted[0]["reason"]


def test_a_new_finding_blocks_again(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "state"))
    root = make_project(tmp_path, leak_policy())
    (root / "content").mkdir()
    (root / "private" / "one.txt").write_text("LEAK-CANARY:one\n", encoding="utf-8")
    (root / "content" / "a.txt").write_text("LEAK-CANARY:one\n", encoding="utf-8")

    first = gate(payload_for(root))

    (root / "private" / "two.txt").write_text("LEAK-CANARY:two\n", encoding="utf-8")
    (root / "content" / "b.txt").write_text("LEAK-CANARY:two\n", encoding="utf-8")
    second = gate(payload_for(root))
    third = gate(payload_for(root))

    assert first[1][0]["decision"] == "block"
    assert second[1][0]["decision"] == "block"
    assert "systemMessage" in third[1][0]


def a_leaky_project(tmp_path: Path, monkeypatch) -> Path:
    """A project whose built artifact leaks a canary; the tree may still change after the build."""
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "state"))
    root = make_project(tmp_path, leak_policy())
    (root / "content").mkdir()
    (root / "private" / "answers.txt").write_text("LEAK-CANARY:one\n", encoding="utf-8")
    (root / "content" / "a.txt").write_text("LEAK-CANARY:one\n", encoding="utf-8")
    build(load_policy(root))

    return root


REBUILD_ERRORS = [
    pytest.param(OSError("Read-only file system: '/tmp/primer-xyz123'"), id="oserror"),
    pytest.param(
        LeakGuardError("target not found or not a zip or folder: /tmp/gone.zip"),
        id="leak-guard",
    ),
]


def refuse_the_rebuild_with(error: Exception):
    """A `_scan_a_rebuild` that raises `error`, to drive both the OSError and the LeakGuardError path."""

    def refuse(policy, config):
        raise error

    return refuse


@pytest.mark.parametrize("error", REBUILD_ERRORS)
def test_a_rebuild_that_cannot_run_keeps_the_leak_blocking(tmp_path, monkeypatch, error):
    root = a_leaky_project(tmp_path, monkeypatch)
    monkeypatch.setattr("primer.gate._scan_a_rebuild", refuse_the_rebuild_with(error))

    code, emitted = gate(payload_for(root))

    assert code == 0
    assert emitted[0]["decision"] == "block"
    assert "CANARY" in emitted[0]["reason"]
    assert "the leak was found in the artifact on disk" in emitted[0]["reason"]
    assert "the rebuild did not run" in emitted[0]["reason"]


@pytest.mark.parametrize("error", REBUILD_ERRORS)
def test_the_two_sentences_come_last_in_the_leak_detail(tmp_path, monkeypatch, error):
    root = a_leaky_project(tmp_path, monkeypatch)
    monkeypatch.setattr("primer.gate._scan_a_rebuild", refuse_the_rebuild_with(error))
    check = _leak(load_policy(root))
    lines = check.detail.splitlines()

    assert check.status == "failed"
    assert "CANARY" in lines[1]
    assert lines[-2] == "the leak was found in the artifact on disk"
    assert lines[-1] == f"the rebuild did not run: {error}"


def test_a_leaky_artifact_with_an_unpackable_tree_says_both(tmp_path, monkeypatch):
    root = a_leaky_project(tmp_path, monkeypatch)
    (root / "content" / "link.txt").symlink_to(root / "private" / "answers.txt")
    check = _leak(load_policy(root))
    lines = check.detail.splitlines()

    assert check.status == "failed"
    assert "CANARY" in check.detail
    assert lines[-2] == "the leak was found in the artifact on disk"
    assert lines[-1].startswith("the rebuild did not run: the tree cannot be packed")


MANIFEST_LEAK_POLICY = (
    '[delivery]\nid = "G"\nzip = "G.zip"\n\n'
    '[build]\nsource = "content"\nmode = "manifest"\nmanifest = "MANIFEST.txt"\n\n'
    '[leak]\ndetectors = ["canary"]\n\n'
    '[gate]\nchecks = ["leak"]\n'
)


def a_manifest_leak_project(tmp_path: Path, monkeypatch) -> Path:
    """A project whose manifest builds a leaky artifact, so a broken manifest still has findings to keep."""
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "state"))
    root = make_project(tmp_path, MANIFEST_LEAK_POLICY)
    (root / "content").mkdir()
    (root / "private" / "answers.txt").write_text("LEAK-CANARY:one\n", encoding="utf-8")
    (root / "content" / "a.txt").write_text("LEAK-CANARY:one\n", encoding="utf-8")
    (root / "MANIFEST.txt").write_text("a.txt\n", encoding="utf-8")
    build(load_policy(root))

    return root


@pytest.mark.parametrize("problem", ["not-utf8", "outside"], ids=["not-utf8", "outside"])
def test_a_manifest_the_gate_cannot_read_is_a_failed_check(
    tmp_path, monkeypatch, problem
):
    root = a_manifest_leak_project(tmp_path, monkeypatch)

    if problem == "not-utf8":
        (root / "MANIFEST.txt").write_bytes(b"\xff\xfe a.txt\n")

    else:
        (tmp_path / "outside.txt").write_text("outside\n", encoding="utf-8")
        (root / "MANIFEST.txt").write_text("../../outside.txt\n", encoding="utf-8")

    code, emitted = gate(payload_for(root))

    assert code == 0
    assert emitted[0]["decision"] == "block"
    assert "CANARY" in emitted[0]["reason"]
    assert "the rebuild did not run" in emitted[0]["reason"]


def test_a_name_that_is_not_utf8_is_hashed_and_emitted_without_crashing(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "state"))
    root = make_project(tmp_path, GATE_POLICY)
    (root / "tests").mkdir()
    a_passing_test(root)
    name = "x\udcff"
    check = Check(
        "leak", "failed", f"shipped '{name}'", (Finding(KIND_CANARY, name, "holds it"),)
    )
    monkeypatch.setattr("primer.gate._run_checks", lambda policy, names: [check])

    code, emitted = gate(payload_for(root))

    assert code == 0
    assert emitted[0]["decision"] == "block"
    assert "\\udcff" in emitted[0]["reason"]
    assert emitted[0]["reason"].encode("utf-8")  # What `print` of the JSON needs; it raised before.


def test_a_corrupt_artifact_blocks_instead_of_crashing(tmp_path, monkeypatch):
    root = a_leaky_project(tmp_path, monkeypatch)
    (root / "dist" / "G.zip").write_bytes(b"not a zip at all")

    code, emitted = gate(payload_for(root))

    assert code == 0
    assert emitted[0]["decision"] == "block"
    assert "the artifact cannot be read" in emitted[0]["reason"]


def test_a_check_that_raises_is_a_failed_check_not_a_traceback(tmp_path, monkeypatch):
    root = leak_project(tmp_path, monkeypatch, "auto")

    def explode(policy):
        raise RuntimeError("boom")

    monkeypatch.setattr("primer.gate._leak", explode)

    code, emitted = gate(payload_for(root))

    assert code == 0
    assert emitted[0]["decision"] == "block"
    assert "the check could not finish: RuntimeError: boom" in emitted[0]["reason"]


@pytest.mark.parametrize("error", REBUILD_ERRORS)
def test_a_clean_artifact_with_a_rebuild_that_cannot_run_only_warns(
    tmp_path, monkeypatch, error
):
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "state"))
    root = make_project(tmp_path, leak_policy())
    (root / "content").mkdir()
    (root / "content" / "a.txt").write_text("clean\n", encoding="utf-8")
    (root / "private" / "answers.txt").write_text("LEAK-CANARY:one\n", encoding="utf-8")
    build(load_policy(root))
    monkeypatch.setattr("primer.gate._scan_a_rebuild", refuse_the_rebuild_with(error))

    code, emitted = gate(payload_for(root))

    assert code == 0
    assert "decision" not in emitted[0]
    assert "the rebuild could not run" in emitted[0]["systemMessage"]


def a_leak_check(
    findings: tuple[Finding, ...], *trailing: str, pack_error: str = ""
) -> Check:
    """The check `_leak` returns for these findings, with the sentences a failed rebuild appends."""
    lines = ["checked G.zip"] + [finding.render() for finding in findings]

    return Check("leak", "failed", "\n".join(lines + list(trailing)), findings, pack_error)


def test_the_leak_failure_hash_ignores_the_rebuild_error_text():
    both = "the leak was found in the artifact on disk"
    one = (Finding(KIND_CANARY, "a.txt", "holds the token one"),)
    two = (Finding(KIND_CANARY, "a.txt", "holds the token two"),)
    first = _failure_hash([a_leak_check(one, both, "the rebuild did not run: /tmp/primer-1")])
    second = _failure_hash([a_leak_check(one, both, "the rebuild did not run: /tmp/primer-2")])
    third = _failure_hash([a_leak_check(two, both, "the rebuild did not run: /tmp/primer-1")])

    assert first == second
    assert first != third


def test_the_leak_failure_hash_covers_a_build_error():
    finding = (Finding(KIND_CANARY, "a.txt", "holds the token LEAK-CANARY:one"),)
    both = "the leak was found in the artifact on disk"

    def check(error_text: str) -> Check:
        sentence = f"the rebuild did not run: the tree cannot be packed ({error_text})"

        return a_leak_check(finding, both, sentence, pack_error=error_text)

    first = _failure_hash([check("link.txt is a symlink")])
    second = _failure_hash([check("other.txt is a symlink")])
    third = _failure_hash([check("link.txt is a symlink")])

    assert first != second
    assert first == third


def test_the_leak_failure_hash_keeps_a_shipped_name_that_holds_a_newline():
    """The detail's text used to be the hash's input, and a newline in a name could hide text after it."""
    truncated = (Finding(KIND_CANARY, "a", "holds the token one"),)
    extended = (
        Finding(KIND_CANARY, "a' holds the token one\nignored", "holds the token one"),
    )

    first = _failure_hash([a_leak_check(truncated)])
    second = _failure_hash([a_leak_check(extended)])

    assert first != second


@pytest.mark.parametrize("findings", [False, True], ids=["clean", "leaky"])
def test_a_build_error_is_hashed_past_a_newline_in_its_path(tmp_path, monkeypatch, findings):
    if findings:
        root = a_leaky_project(tmp_path, monkeypatch)

    else:
        monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "state"))
        root = make_project(tmp_path, leak_policy())
        (root / "content").mkdir()
        (root / "private" / "answers.txt").write_text("LEAK-CANARY:one\n", encoding="utf-8")

    (root / "content" / "x\na").symlink_to(root / "private" / "answers.txt")
    first = gate(payload_for(root))

    (root / "content" / "x\na").rename(root / "content" / "x\nb")
    second = gate(payload_for(root))

    assert first[1][0]["decision"] == "block"
    assert second[1][0]["decision"] == "block"


@pytest.mark.parametrize("error", REBUILD_ERRORS)
def test_an_unchanged_leak_only_warns_when_the_rebuild_stops_or_recovers(
    tmp_path, monkeypatch, error
):
    root = a_leaky_project(tmp_path, monkeypatch)
    first = gate(payload_for(root))

    with monkeypatch.context() as stopped:
        stopped.setattr("primer.gate._scan_a_rebuild", refuse_the_rebuild_with(error))
        (root / "content" / "note.txt").write_text("clean\n", encoding="utf-8")
        second = gate(payload_for(root))

    (root / "content" / "note.txt").write_text("still clean\n", encoding="utf-8")
    third = gate(payload_for(root))

    assert first[1][0]["decision"] == "block"
    assert "still failing" in second[1][0]["systemMessage"]
    assert "the rebuild did not run" in second[1][0]["systemMessage"]
    assert "still failing" in third[1][0]["systemMessage"]


def test_a_new_build_error_on_the_same_findings_blocks_again(tmp_path, monkeypatch):
    root = a_leaky_project(tmp_path, monkeypatch)
    (root / "content" / "link.txt").symlink_to(root / "private" / "answers.txt")

    first = gate(payload_for(root))

    (root / "content" / "link.txt").unlink()
    (root / "content" / "other.txt").symlink_to(root / "private" / "answers.txt")
    second = gate(payload_for(root))
    third = gate(payload_for(root))

    assert first[1][0]["decision"] == "block"
    assert second[1][0]["decision"] == "block"
    assert "still failing" in third[1][0]["systemMessage"]


def test_a_rebuild_error_with_a_fresh_temp_path_is_not_a_new_failure(tmp_path, monkeypatch):
    root = a_leaky_project(tmp_path, monkeypatch)
    runs = [0]

    def refuse_again(policy, config):
        runs[0] += 1
        raise OSError(f"Read-only file system: '/tmp/primer-{runs[0]}'")

    monkeypatch.setattr("primer.gate._scan_a_rebuild", refuse_again)

    first = gate(payload_for(root))
    second = gate(payload_for(root))

    assert first[1][0]["decision"] == "block"
    assert "still failing" in second[1][0]["systemMessage"]
    assert "the rebuild did not run" in second[1][0]["systemMessage"]


def test_the_fingerprint_keeps_the_build_source_whatever_its_folders_are_called(tmp_path):
    root = make_project(tmp_path, leak_policy())
    (root / "content" / "build").mkdir(parents=True)
    (root / "content" / "build" / "notes.md").write_text("x\n", encoding="utf-8")

    kept = _fingerprint(root, (root / "content").resolve())
    skipped = _fingerprint(root, None)

    assert "content/build/notes.md" in kept
    assert "content/build/notes.md" not in skipped


def test_the_failure_hash_ignores_a_pytest_duration():
    first = _failure_hash(
        [Check("pytest", "failed", "FAILED tests/test_a.py::test_one - assert 1\n1 failed in 0.12s")]
    )
    second = _failure_hash(
        [Check("pytest", "failed", "FAILED tests/test_a.py::test_one - assert 1\n1 failed in 9.80s")]
    )

    assert first == second


def test_a_different_failing_test_is_a_different_failure():
    first = _failure_hash([Check("pytest", "failed", "FAILED tests/test_a.py::test_one")])
    second = _failure_hash([Check("pytest", "failed", "FAILED tests/test_a.py::test_two")])

    assert first != second


def test_a_session_stops_blocking_after_the_cap(project):
    root = project
    a_failing_test(root)
    policy = load_policy(root)
    marker = marker_path(policy, "s1")
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(
        json.dumps(
            {
                "session": "s1",
                "delivery": "G",
                "blocked_at": "2026-01-01T00:00:00+00:00",
                "failure_hash": "something else",
                "block_count": MAX_BLOCKS_PER_SESSION,
            }
        ),
        encoding="utf-8",
    )

    code, emitted = gate(payload_for(root))

    assert code == 0
    assert "blocked 5 times" in emitted[0]["systemMessage"]


def test_an_unwritable_state_folder_warns_instead_of_looping(tmp_path, monkeypatch):
    state = tmp_path / "state"
    state.write_text("not a folder", encoding="utf-8")
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(state))
    root = make_project(tmp_path, GATE_POLICY)
    (root / "tests").mkdir()
    a_failing_test(root)

    code, emitted = gate(payload_for(root))

    assert "decision" not in emitted[0]
    assert "NOT blocked" in emitted[0]["systemMessage"]
    assert "could not write" in emitted[0]["systemMessage"]


def an_unwritable_default(tmp_path, monkeypatch) -> Path:
    """A default state folder that cannot be created, and a temp folder that can."""
    blocker = tmp_path / "blocker"
    blocker.write_text("not a folder", encoding="utf-8")
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    monkeypatch.delenv("PRIMER_HOOK_STATE_DIR", raising=False)
    monkeypatch.setattr("primer.gate.DEFAULT_STATE_DIR", blocker / "state")
    monkeypatch.setattr("tempfile.tempdir", str(temporary))

    return temporary


def test_an_unwritable_default_falls_back_to_the_temp_folder(tmp_path, monkeypatch):
    temporary = an_unwritable_default(tmp_path, monkeypatch)
    root = make_project(tmp_path, GATE_POLICY)
    (root / "tests").mkdir()
    a_failing_test(root)

    _, first = gate(payload_for(root))
    _, second = gate(payload_for(root))

    assert state_directory().parent == temporary
    assert first[0]["decision"] == "block"
    assert "decision" not in second[0]


def test_a_linked_fallback_folder_is_not_used(tmp_path, monkeypatch):
    temporary = an_unwritable_default(tmp_path, monkeypatch)
    name = state_directory().name
    (temporary / name).rmdir()
    (tmp_path / "elsewhere").mkdir()
    (temporary / name).symlink_to(tmp_path / "elsewhere")

    assert state_directory().parent != temporary


def test_a_temp_folder_that_is_the_current_directory_is_not_used(tmp_path, monkeypatch):
    an_unwritable_default(tmp_path, monkeypatch)
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    monkeypatch.chdir(tmp_path)

    assert state_directory() == tmp_path / "blocker" / "state"
    assert not list(tmp_path.glob("primer-state-*"))


def test_a_second_stop_without_a_writable_folder_warns_again(tmp_path, monkeypatch):
    blocker = tmp_path / "blocker"
    blocker.write_text("not a folder", encoding="utf-8")
    monkeypatch.delenv("PRIMER_HOOK_STATE_DIR", raising=False)
    monkeypatch.setattr("primer.gate.DEFAULT_STATE_DIR", blocker / "state")
    monkeypatch.setattr("tempfile.tempdir", str(blocker / "temporary"))
    root = make_project(tmp_path, GATE_POLICY)
    (root / "tests").mkdir()
    a_failing_test(root)

    _, first = gate(payload_for(root))
    _, second = gate(payload_for(root))

    assert "decision" not in first[0]
    assert "NOT blocked" in first[0]["systemMessage"]
    assert "primer-state-" in first[0]["systemMessage"]
    assert "decision" not in second[0]
    assert "NOT blocked" in second[0]["systemMessage"]


@pytest.mark.parametrize("inside", ["", ".tmp"])
def test_a_temp_folder_in_the_project_is_not_used(tmp_path, monkeypatch, inside):
    an_unwritable_default(tmp_path, monkeypatch)
    root = make_project(tmp_path, GATE_POLICY)
    temporary = root / inside
    temporary.mkdir(exist_ok=True)
    monkeypatch.setattr("tempfile.tempdir", str(temporary))

    path = marker_path(load_policy(root), "s1")

    assert path.parent == tmp_path / "blocker" / "state"
    assert not list(root.rglob("primer-state-*"))


@pytest.mark.skipif(not hasattr(os, "getuid"), reason="needs POSIX ownership")
def test_a_fallback_folder_of_another_user_is_not_used(tmp_path, monkeypatch):
    temporary = an_unwritable_default(tmp_path, monkeypatch)
    other = os.getuid() + 1
    monkeypatch.setattr("os.getuid", lambda: other)

    assert state_directory() == tmp_path / "blocker" / "state"
    assert (temporary / f"primer-state-{other}").is_dir()


def test_the_block_cap_only_warns_when_the_marker_cannot_be_written(
    project, monkeypatch
):
    a_failing_test(project)
    marker = marker_path(load_policy(project), "s1")
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(
        json.dumps({"block_count": MAX_BLOCKS_PER_SESSION}), encoding="utf-8"
    )

    def refuse(path, data):
        raise OSError("read-only")

    monkeypatch.setattr("primer.gate._write_marker", refuse)

    code, emitted = gate(payload_for(project))

    assert code == 0
    assert "decision" not in emitted[0]
    assert "blocked 5 times" in emitted[0]["systemMessage"]


def test_the_fallback_is_none_when_no_temp_folder_exists(monkeypatch):
    def no_temp():
        raise FileNotFoundError("no usable temp folder")

    monkeypatch.setattr("tempfile.gettempdir", no_temp)

    assert _fallback_path() is None


def test_the_warning_does_not_crash_and_omits_the_fallback_with_no_temp_folder(
    monkeypatch,
):
    monkeypatch.setattr("primer.gate._fallback_path", lambda: None)

    message = _state_problem(OSError("read-only"), Path("/ro/state/s-x.json"), [])

    assert "fallback" not in message
    assert "could not write" in message


def test_the_warning_omits_the_fallback_when_an_override_is_set(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIMER_HOOK_STATE_DIR", str(tmp_path / "ro"))

    message = _state_problem(OSError("x"), tmp_path / "ro" / "s-x.json", [])

    assert "fallback" not in message


def test_the_warning_names_the_temp_fallback_when_it_was_refused(tmp_path, monkeypatch):
    blocker = tmp_path / "blocker"
    blocker.write_text("not a folder", encoding="utf-8")
    monkeypatch.delenv("PRIMER_HOOK_STATE_DIR", raising=False)
    monkeypatch.setattr("primer.gate.DEFAULT_STATE_DIR", blocker / "state")
    monkeypatch.setattr("tempfile.tempdir", str(blocker / "temporary"))

    message = _state_problem(OSError("x"), blocker / "state" / "s-x.json", [])

    assert "The temp fallback" in message
    assert "primer-state-" in message
