"""The code-style tool: every rule fires where it should, and Primer's own tree stays clean."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools import check_code_style

REPO_ROOT = Path(__file__).resolve().parent.parent

CLEAN_MODULE = '"""A module."""\n\n\ndef add(first: int, second: int) -> int:\n    """Add two numbers."""\n    return first + second\n'


def rules_in(text: str, path: str = "sample.py") -> set[str]:
    """The rule names a snippet breaks."""
    return {
        violation.rule
        for violation in check_code_style.check_source(text, path)
    }


def test_a_module_without_a_docstring_is_flagged() -> None:
    assert "module-docstring" in rules_in("print(1)\n")


def test_a_missing_type_hint_is_flagged() -> None:
    snippet = '"""A module."""\n\n\ndef add(first, second):\n    """Add two."""\n    return first + second\n'

    assert "type-hints" in rules_in(snippet)


def test_a_clean_module_breaks_nothing() -> None:
    assert rules_in(CLEAN_MODULE) == set()


def test_a_comment_without_a_period_is_flagged() -> None:
    assert "comment-period" in rules_in('"""A module."""\n\n# spilled\n')


def test_a_docstring_paragraph_without_a_period_is_flagged() -> None:
    snippet = '"""A module."""\n\n\ndef run() -> None:\n    """does a thing"""\n'

    assert "docstring-period" in rules_in(snippet)


def test_a_branch_without_a_blank_line_above_is_flagged() -> None:
    snippet = (
        '"""A module."""\n\n\ndef choose(flag: bool) -> int:\n    """Choose."""\n'
        "    if flag:\n        return 1\n    else:\n        return 2\n"
    )

    assert "blank-before-branch" in rules_in(snippet)


def test_a_constant_below_the_functions_is_flagged() -> None:
    snippet = '"""A module."""\n\n\ndef run() -> int:\n    """One."""\n    return 1\n\n\nVALUE = 2\n'

    assert "constants-above-functions" in rules_in(snippet)


def test_a_wall_of_statements_is_flagged() -> None:
    snippet = (
        '"""A module."""\n\n\ndef run() -> int:\n    """Steps."""\n'
        "    first = 1\n    second = 2\n    third = 3\n    fourth = 4\n"
        "    fifth = 5\n    sixth = 6\n    seventh = 7\n\n"
        "    return first + second + third + fourth + fifth + sixth + seventh\n"
    )

    assert "blank-between-steps" in rules_in(snippet)


def test_an_abbreviation_is_flagged() -> None:
    snippet = (
        '"""A module."""\n\n\ndef run() -> None:\n    """Set."""\n'
        "    tmp_value = 1\n\n    print(tmp_value)\n"
    )

    assert "abbreviation" in rules_in(snippet)


def test_a_test_file_may_skip_fixture_typing() -> None:
    snippet = '"""A test."""\n\n\ndef test_something(tmp_path):\n    assert tmp_path\n'

    assert "type-hints" not in rules_in(snippet, "tests/test_sample.py")


def test_the_baseline_accepts_only_what_it_lists(tmp_path: Path) -> None:
    baseline = tmp_path / "baseline.json"
    violations = check_code_style.check_source("print(1)\n", "sample.py")
    check_code_style.write_baseline(violations, baseline)

    still_new, stale = check_code_style.split_by_baseline(
        violations, check_code_style.load_baseline(baseline)
    )
    assert still_new == []
    assert stale == []


def test_a_baseline_entry_that_no_longer_applies_is_reported(tmp_path: Path) -> None:
    baseline = tmp_path / "baseline.json"
    violations = check_code_style.check_source("print(1)\n", "sample.py")
    check_code_style.write_baseline(violations, baseline)

    still_new, stale = check_code_style.split_by_baseline(
        [], check_code_style.load_baseline(baseline)
    )
    assert still_new == []
    assert len(stale) == len(violations)


def test_a_skipped_folder_is_not_read(tmp_path: Path) -> None:
    skipped = tmp_path / ".venv" / "module.py"
    skipped.parent.mkdir(parents=True)
    skipped.write_text("print(1)\n", encoding="utf-8")

    assert check_code_style.check_files([skipped], root=tmp_path) == []


def test_update_baseline_refuses_a_file_list() -> None:
    with pytest.raises(SystemExit):
        check_code_style.main(["--update-baseline", "src/primer/gate.py"])


def test_primer_itself_passes_its_own_baseline() -> None:
    assert check_code_style.main([]) == 0
