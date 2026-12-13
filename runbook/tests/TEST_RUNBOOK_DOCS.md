# test_runbook_docs.py

> **Add tests here when:** changing how test scripts and their pages in `runbook/tests/` must match: the naming rule, what counts as a page, the opening line, the two-phase folders, or the diagram requirement.

- **Kind:** pure Python. It only reads files: `tests/*.py` beside `runbook/tests/*.md`, and `runbook/`.
- **Covers:** every script in `tests/` has a page named after it (upper-case stem plus `.md`, so
  `test_policy.py` needs `TEST_POLICY.md` and `helpers.py` needs `HELPERS.md`); every page except
  `INDEX.md` matches a script, so there are no orphans; every page is linked from `INDEX.md` as
  `(NAME.md)`; every link in `INDEX.md` points at a file that exists (web addresses and `#` anchors are
  skipped, and an anchor after a file name is ignored); the third line of every page contains
  "Add tests here when:"; every top-level page in `runbook/` says when to load it; `ARCHITECTURE.md` keeps
  its Mermaid diagrams; and every file in `runbook/discussions/` and `runbook/next_steps/` opens with a
  title, a blank line and a non-empty one-line summary.
- **Not here:** what a page says about its script. Only that it exists, is listed, opens correctly and
  keeps a diagram is checked.
- **Known gaps:** a row that links the right file next to the wrong description is not caught; that needs a
  person. Only `INDEX.md` is checked for links, not the other pages.
