"""Every test script has a page in runbook/tests/, and every page has a script.

The routing table and the two-phase folders are checked here too, so a page nobody links and a plan
file that cannot be skimmed fail in CI instead of in review.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = ROOT / "tests"
RUNBOOK = ROOT / "runbook"
DOCS_DIR = RUNBOOK / "tests"

TRIGGER = "Add tests here when:"
LOAD_WHEN = "Load when:"
LINK_TARGET = re.compile(r"\]\(([^)\s]+)\)")
SCHEME = re.compile(r"[a-z][a-z0-9+.-]*:", re.IGNORECASE)
PLAN_DIRECTORIES = ("discussions", "next_steps")
MINIMUM_DIAGRAMS = 3


def expected_page_name(script: Path) -> str:
    """tests/test_policy.py -> TEST_POLICY.md, tests/helpers.py -> HELPERS.md."""
    return f"{script.stem.upper()}.md"


def scripts() -> list[Path]:
    """Every script in tests/, each of which needs a page."""
    return sorted(TESTS_DIR.glob("*.py"))


def pages() -> list[Path]:
    """Every page in runbook/tests/ except the routing table, which is not about one script."""
    assert DOCS_DIR.is_dir(), "runbook/tests/ is missing"

    return sorted(path for path in DOCS_DIR.glob("*.md") if path.name != "INDEX.md")


def index_text() -> str:
    """The routing table."""
    path = DOCS_DIR / "INDEX.md"
    assert path.is_file(), "runbook/tests/INDEX.md is missing"

    return path.read_text(encoding="utf-8")


def test_every_test_script_has_a_page() -> None:
    present = {page.name for page in pages()}
    missing = [
        f"{script.name} -> runbook/tests/{expected_page_name(script)}"
        for script in scripts()
        if expected_page_name(script) not in present
    ]

    assert not missing, (
        "These test scripts have no page in runbook/tests/ (copy the shape of an existing one, "
        "then add it to INDEX.md):\n  " + "\n  ".join(missing)
    )


def test_every_page_has_a_test_script() -> None:
    expected = {expected_page_name(script) for script in scripts()}
    orphans = [page.name for page in pages() if page.name not in expected]

    assert not orphans, (
        "These pages match no test script (delete them, or fix the name: upper-case stem of the "
        "script plus .md):\n  " + "\n  ".join(orphans)
    )


def test_every_page_is_listed_in_the_index() -> None:
    text = index_text()
    unlisted = [page.name for page in pages() if f"({page.name})" not in text]

    assert not unlisted, (
        "INDEX.md has no link to these pages (add a row to its routing table, linking them as "
        "(NAME.md)):\n  " + "\n  ".join(unlisted)
    )


def test_every_link_in_the_index_points_at_a_real_page() -> None:
    dead = []

    for target in LINK_TARGET.findall(index_text()):
        if SCHEME.match(target) or target.startswith("#"):
            continue

        path = target.split("#", 1)[0]

        if not (DOCS_DIR / path).exists():
            dead.append(target)

    assert not dead, (
        "INDEX.md links to files that do not exist (fix the name, or delete the row):\n  "
        + "\n  ".join(dead)
    )


def test_every_page_opens_with_its_trigger_line() -> None:
    wrong = []

    for page in pages():
        lines = page.read_text(encoding="utf-8").splitlines()

        if len(lines) < 3 or TRIGGER not in lines[2]:
            wrong.append(page.name)

    assert not wrong, (
        f'The third line of these pages must hold "{TRIGGER}":\n  ' + "\n  ".join(wrong)
    )


def test_every_top_level_page_says_when_to_load_it() -> None:
    wrong = []

    for page in sorted(RUNBOOK.glob("*.md")):
        opening = "\n".join(page.read_text(encoding="utf-8").splitlines()[:10])

        if LOAD_WHEN not in opening:
            wrong.append(page.name)

    assert not wrong, (
        'These pages must open with a "> **Load when:**" line:\n  ' + "\n  ".join(wrong)
    )


def test_the_architecture_page_keeps_its_diagrams() -> None:
    text = (RUNBOOK / "ARCHITECTURE.md").read_text(encoding="utf-8")
    diagrams = text.count("```mermaid")

    assert diagrams >= MINIMUM_DIAGRAMS, (
        f"ARCHITECTURE.md holds {diagrams} Mermaid diagrams; the runbook expects at least "
        f"{MINIMUM_DIAGRAMS}: the boundaries, the modules, policy resolution, the leak guard, "
        "the gate and the work loop"
    )


def test_every_plan_file_opens_with_a_title_and_a_summary() -> None:
    wrong = []

    for directory_name in PLAN_DIRECTORIES:
        directory = RUNBOOK / directory_name
        assert directory.is_dir(), f"runbook/{directory_name}/ is missing"

        for path in sorted(directory.glob("*.md")):
            lines = path.read_text(encoding="utf-8").splitlines()
            has_title = bool(lines) and lines[0].startswith("# ")
            has_summary = (
                len(lines) >= 3 and not lines[1].strip() and bool(lines[2].strip())
            )

            if not (has_title and has_summary):
                wrong.append(f"{directory_name}/{path.name}")

    assert not wrong, (
        "These plan files must open with a title, a blank line and a one-line summary, so that "
        "`head -n 3` says what they are:\n  " + "\n  ".join(wrong)
    )
