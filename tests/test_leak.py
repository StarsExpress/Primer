"""The leak engine: each detector, the skip rules, and the exit codes of the command."""

from __future__ import annotations

import shutil

import pytest
from helpers import (
    leak_policy,
    make_project,
    secret_lines,
    write_lines,
    zip_folder,
)

from primer.cli import main
from primer.leak import (
    KIND_CANARY,
    KIND_CONTENT,
    KIND_FILE,
    KIND_LINE,
    KIND_PATH,
    LeakConfig,
    LeakGuardError,
    find_leaks,
)
from primer.policy import load_policy

ALL = '["canary", "file_hash", "window", "long_line", "basename", "mirror"]'


def check(root, target=None):
    """Run the engine on a project folder; returns the kinds found (sorted)."""
    config = LeakConfig.from_policy(load_policy(root))
    findings, _ = find_leaks(config, target or root / "deliverable")

    return sorted(finding.kind for finding in findings)


def test_a_clean_deliverable_has_no_findings(tmp_path):
    root = make_project(tmp_path, leak_policy(detectors=ALL))
    write_lines(root / "private" / "gold" / "answers.txt", secret_lines("gold", 20))
    write_lines(root / "deliverable" / "README.md", ["# Deliverable", "nothing secret here"])

    assert check(root) == []


# ---- canary -------------------------------------------------------------------------------------


def test_a_private_canary_in_the_deliverable_is_found_and_an_unknown_one_is_not(tmp_path):
    root = make_project(tmp_path, leak_policy(detectors='["canary"]'))
    write_lines(
        root / "private" / "eval" / "hidden.md", ["LEAK-CANARY:abc-123", "secret"]
    )
    write_lines(root / "deliverable" / "notes.md", ["see LEAK-CANARY:abc-123 here"])

    assert check(root) == [KIND_CANARY]

    write_lines(root / "deliverable" / "notes.md", ["see LEAK-CANARY:other-999 here"])

    assert check(root) == []


# ---- file_hash ----------------------------------------------------------------------------------


def test_an_identical_file_is_found_and_a_changed_one_is_not(tmp_path):
    root = make_project(tmp_path, leak_policy(detectors='["file_hash"]'))
    secret = write_lines(root / "private" / "eval" / "hidden.jsonl", ["a short secret"])
    shutil.copy(secret, root / "deliverable" / "renamed.jsonl")

    assert check(root) == [KIND_FILE]

    write_lines(root / "deliverable" / "renamed.jsonl", ["a short secret", "plus one line"])

    assert check(root) == []


def test_a_private_file_that_is_not_text_is_still_caught_by_its_hash(tmp_path):
    root = make_project(tmp_path, leak_policy(detectors='["file_hash", "window"]'))
    blob = root / "private" / "weights.bin"
    blob.write_bytes(b"\xff\xfe\x00\x01 not utf-8 \xff")
    (root / "deliverable" / "model.bin").write_bytes(blob.read_bytes())

    assert check(root) == [KIND_FILE]


# ---- window -------------------------------------------------------------------------------------


def test_a_pasted_block_is_found_even_when_case_and_spacing_differ(tmp_path):
    body = "window_lines = 8\nwindow_min_distinct = 4\n"
    root = make_project(tmp_path, leak_policy(body, detectors='["window"]'))
    lines = secret_lines("gold", 40)
    write_lines(root / "private" / "gold.txt", lines)
    pasted = [line.upper().replace(" ", "   ") for line in lines[10:18]]
    write_lines(root / "deliverable" / "doc.md", ["intro", *pasted, "outro"])

    assert check(root) == [KIND_CONTENT]


def test_a_block_shorter_than_the_window_is_not_found(tmp_path):
    body = "window_lines = 8\nwindow_min_distinct = 4\n"
    root = make_project(tmp_path, leak_policy(body, detectors='["window"]'))
    lines = secret_lines("gold", 40)
    write_lines(root / "private" / "gold.txt", lines)
    write_lines(root / "deliverable" / "doc.md", lines[10:17])

    assert check(root) == []


def test_data_with_few_distinct_lines_is_never_indexed(tmp_path):
    body = "window_lines = 8\nwindow_min_distinct = 4\n"
    root = make_project(tmp_path, leak_policy(body, detectors='["window"]'))
    labels = ["O O O", "B-city O"] * 20
    write_lines(root / "private" / "labels.out", labels)
    write_lines(root / "deliverable" / "labels.out", labels)

    assert check(root) == []


# ---- long_line ----------------------------------------------------------------------------------


def test_a_long_line_is_found_at_the_limit_and_not_below_it(tmp_path):
    root = make_project(
        tmp_path, leak_policy("long_line_chars = 80\n", '["long_line"]')
    )
    answer = "x" * 80
    write_lines(root / "private" / "answers.txt", [answer, "y" * 79])
    write_lines(root / "deliverable" / "a.md", ["see " + answer[:76] + "xxxx"])

    assert check(root) == []  # 'see ' + 80 chars is a different line.

    write_lines(root / "deliverable" / "a.md", [answer])

    assert check(root) == [KIND_LINE]

    write_lines(root / "deliverable" / "a.md", ["y" * 79])

    assert check(root) == []


def test_comment_lines_are_not_indexed_as_long_lines(tmp_path):
    root = make_project(
        tmp_path, leak_policy("long_line_chars = 40\n", '["long_line"]')
    )
    comment = "# " + "z" * 60
    write_lines(root / "private" / "build.py", [comment])
    write_lines(root / "deliverable" / "build.py", [comment])

    assert check(root) == []


def test_a_shared_line_may_appear_on_both_sides(tmp_path):
    shared = "def chat(self, session_id: str, user_id: str, message: str) -> dict:  # interface"
    body = f'long_line_chars = 40\nshared_lines = ["{shared}"]\n'
    root = make_project(tmp_path, leak_policy(body, '["long_line"]'))
    write_lines(root / "private" / "ref.py", [shared, *secret_lines("ref", 3)])
    write_lines(root / "deliverable" / "template.py", [shared])

    assert check(root) == []


def test_a_detector_that_is_switched_off_finds_nothing(tmp_path):
    root = make_project(tmp_path, leak_policy(detectors='["canary"]'))
    lines = secret_lines("gold", 12)
    write_lines(root / "private" / "gold.txt", lines)
    write_lines(root / "deliverable" / "doc.md", lines)

    assert check(root) == []


# ---- basename and mirror ------------------------------------------------------------------------


def test_a_shipped_file_with_a_private_name_is_found_in_any_folder(tmp_path):
    root = make_project(tmp_path, leak_policy(detectors='["basename"]'))
    write_lines(root / "private" / "eval" / "hidden_tests.py", ["pass"])
    write_lines(root / "deliverable" / "tests" / "hidden_tests.py", ["pass"])

    assert check(root) == [KIND_PATH]


def test_basename_exempt_skips_only_the_name_check_but_the_content_is_still_scanned(
    tmp_path,
):
    body = 'basename_exempt = ["readme.md"]\nskip_private_names = []\n'
    root = make_project(tmp_path, leak_policy(body, '["basename", "canary"]'))
    write_lines(root / "private" / "README.md", ["LEAK-CANARY:in-readme"])
    write_lines(root / "deliverable" / "README.md", ["a different readme"])

    assert check(root) == []

    write_lines(root / "deliverable" / "other.md", ["LEAK-CANARY:in-readme"])

    assert check(root) == [KIND_CANARY]


def test_skip_private_names_removes_the_file_from_every_detector(tmp_path):
    body = 'skip_private_names = ["readme.md"]\n'
    root = make_project(tmp_path, leak_policy(body, '["canary", "basename"]'))
    write_lines(root / "private" / "README.md", ["LEAK-CANARY:in-readme"])
    write_lines(root / "deliverable" / "other.md", ["LEAK-CANARY:in-readme"])
    write_lines(root / "deliverable" / "README.md", ["x"])

    assert check(root) == []


def test_a_shipped_file_where_a_gold_file_mirrors_it_is_found(tmp_path):
    body = '[leak.mirror]\nprivate_subdir = "gold"\nprefix = "data/"\n'
    root = make_project(tmp_path, leak_policy(detectors='["mirror"]\n') + body)
    write_lines(root / "private" / "gold" / "atis" / "test" / "seq.out", ["O B-city"])
    write_lines(root / "deliverable" / "data" / "atis" / "test" / "seq.out", ["empty"])

    assert check(root) == [KIND_PATH]


def test_a_mirrored_path_is_also_found_inside_a_wrapping_folder(tmp_path):
    body = '[leak.mirror]\nprivate_subdir = "gold"\nprefix = "data/"\n'
    root = make_project(tmp_path, leak_policy(detectors='["mirror"]\n') + body)
    write_lines(root / "private" / "gold" / "atis" / "test" / "seq.out", ["O B-city"])
    write_lines(
        root / "deliverable" / "CAI_1a" / "data" / "atis" / "test" / "seq.out", ["empty"]
    )
    write_lines(root / "deliverable" / "data" / "atis" / "train" / "seq.out", ["train is fine"])

    assert check(root) == [KIND_PATH]


# ---- which private files are read ---------------------------------------------------------------


def test_the_local_folder_is_never_scanned(tmp_path):
    root = make_project(
        tmp_path, leak_policy(detectors='["long_line", "file_hash"]')
    )
    secret = write_lines(
        root / "private" / "LOCAL" / "scratch.txt", secret_lines("local", 3)
    )
    shutil.copy(secret, root / "deliverable" / "scratch.txt")

    assert check(root) == []


def test_a_private_file_with_an_unusual_suffix_is_scanned_by_default(tmp_path):
    root = make_project(tmp_path, leak_policy(detectors='["long_line"]'))
    lines = secret_lines("gold", 3)
    write_lines(root / "private" / "gold" / "test.out", lines)
    write_lines(root / "deliverable" / "doc.md", lines[:1])

    assert check(root) == [KIND_LINE]


def test_skip_private_suffixes_leaves_those_files_out_of_the_text_detectors(tmp_path):
    body = 'skip_private_suffixes = [".py"]\n'
    root = make_project(tmp_path, leak_policy(body, '["long_line", "basename"]'))
    lines = secret_lines("builder", 3)
    write_lines(root / "private" / "eval" / "build_held_out.py", lines)
    write_lines(root / "deliverable" / "doc.md", lines[:1])

    assert check(root) == []

    write_lines(root / "deliverable" / "build_held_out.py", ["pass"])

    assert check(root) == [KIND_PATH]  # the name check still sees the skipped file.


# ---- targets ------------------------------------------------------------------------------------


def test_a_zip_is_checked_like_a_folder(tmp_path):
    root = make_project(tmp_path, leak_policy(detectors='["long_line"]'))
    lines = secret_lines("gold", 3)
    write_lines(root / "private" / "gold.txt", lines)
    write_lines(root / "deliverable" / "doc.md", lines[:1])
    built = zip_folder(root / "deliverable", tmp_path / "deliverable.zip")

    assert check(root, built) == [KIND_LINE]


def test_a_missing_target_is_an_error(tmp_path):
    root = make_project(tmp_path, leak_policy())

    with pytest.raises(LeakGuardError):
        check(root, tmp_path / "does_not_exist.zip")


# ---- the command and its exit codes -------------------------------------------------------------


def test_exit_code_0_when_clean_and_1_when_a_leak_is_found(tmp_path, capsys):
    root = make_project(tmp_path, leak_policy(detectors='["long_line"]'))
    lines = secret_lines("gold", 3)
    write_lines(root / "private" / "gold.txt", lines)
    write_lines(root / "deliverable" / "doc.md", ["harmless"])

    assert main(["leak", "--root", str(root), "--target", str(root / "deliverable")]) == 0
    assert "OK" in capsys.readouterr().out

    write_lines(root / "deliverable" / "doc.md", lines[:1])

    assert main(["leak", "--root", str(root), "--target", str(root / "deliverable")]) == 1

    output = capsys.readouterr().out

    assert "FAIL" in output and "LINE LEAK" in output
    assert lines[0] not in output  # the report never prints the secret itself.


def test_exit_code_2_when_there_is_no_policy(tmp_path, capsys):
    assert main(["leak", "--root", str(tmp_path), "--target", str(tmp_path)]) == 2
    assert "policy problem" in capsys.readouterr().err


def test_exit_code_2_when_the_policy_is_wrong(tmp_path, capsys):
    root = make_project(tmp_path, leak_policy("window_line = 3\n"))

    assert main(["leak", "--root", str(root), "--target", str(root / "deliverable")]) == 2
    assert "window_line" in capsys.readouterr().err


def test_exit_code_2_when_private_is_missing(tmp_path, capsys):
    root = make_project(tmp_path, leak_policy())
    shutil.rmtree(root / "private")

    assert main(["leak", "--root", str(root), "--target", str(root / "deliverable")]) == 2
    assert "private dir not found" in capsys.readouterr().err


def test_exit_code_2_when_the_target_is_missing(tmp_path, capsys):
    root = make_project(tmp_path, leak_policy())

    assert (
        main(["leak", "--root", str(root), "--target", str(tmp_path / "nope.zip")]) == 2
    )
    assert "target not found" in capsys.readouterr().err


def test_the_default_target_is_the_zip_in_the_publish_folder(tmp_path):
    root = make_project(tmp_path, leak_policy(detectors='["long_line"]'))
    lines = secret_lines("gold", 3)
    write_lines(root / "private" / "gold.txt", lines)
    write_lines(root / "deliverable" / "doc.md", lines[:1])
    (root / "dist").mkdir()
    zip_folder(root / "deliverable", root / "dist" / "T.zip")

    assert main(["leak", "--root", str(root)]) == 1


def test_the_leak_invariant_is_printed_when_it_is_set(tmp_path, capsys):
    policy = (
        '[delivery]\nid = "T"\nzip = "T.zip"\n'
        'leak_invariant = "Nothing from private/ may appear in the deliverable"\n'
    )
    root = make_project(tmp_path, policy)
    (root / "deliverable" / "a.txt").write_text("clean\n", encoding="utf-8")

    assert main(["leak", "--root", str(root), "--target", str(root / "deliverable")]) == 0
    assert "invariant: Nothing from private/ may appear" in capsys.readouterr().out


def test_no_invariant_line_when_the_key_is_empty(tmp_path, capsys):
    root = make_project(tmp_path)
    (root / "deliverable" / "a.txt").write_text("clean\n", encoding="utf-8")

    assert main(["leak", "--root", str(root), "--target", str(root / "deliverable")]) == 0
    assert "invariant:" not in capsys.readouterr().out
