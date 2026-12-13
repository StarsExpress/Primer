# test_code_style.py

> **Add tests here when:** changing `tools/check_code_style.py` — a rule, an exemption, the baseline, or the command line — or the "Code style" rule of INVARIANTS.md that it checks.

- **Kind:** pure Python. Snippets are fed to `check_source()` as text, so a rule needs no file; the baseline
  and the command line are exercised against a temporary baseline file.
- **Covers:** each implemented rule has a snippet that breaks it and one that does not: a module docstring;
  type hints on every parameter and return; a blank line before `elif` / `else` / `except` / `finally`; a
  period ending a comment; a period ending each prose paragraph of a docstring; `snake_case` names with no
  known abbreviation; module constants above the first function; and no more than
  `MAX_STATEMENTS_WITHOUT_BLANK_LINE` statements in a row. A clean module breaks nothing. `tests/` skips
  type hints, abbreviations, constant order and the wall rule, which the suite proves with one snippet. The
  baseline forgives only what it lists, a stale entry is reported, a skipped folder is never read, and
  `--update-baseline` refuses a file list. The last test runs the checker over this repository and requires
  exit 0, which is what keeps the baseline empty.
- **Not here:** formatting (there is no `black` here), and the rules that need judgment: that a name is
  spelled out beyond the abbreviation list, or that a blank line sits between *steps* rather than merely
  somewhere.
- **Known gaps:** the checker only counts statements, so a block of six long ones passes. A rule that needs
  a person's judgment is not mechanical and is not tested.
