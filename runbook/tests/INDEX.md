# Tests index

> **Load when:** you add a feature or fix a bug and need to know which test file to extend, or whether a new file is needed.

Every script in `tests/` has a document in this folder named after it in upper case
(`tests/test_policy.py` → `TEST_POLICY.md`, `tests/helpers.py` → `HELPERS.md`), and the third line of
every document starts with "Add tests here when:", so all of them can be scanned at once:

```bash
grep -H "Add tests here when" runbook/tests/*.md
```

## Which Test File For Which Change

| Change | Add the test to | Kind |
|---|---|---|
| Finding, merging or validating `.primer/policy.toml`; a reserved table; `validate_table` / `validate_required` for a companion | `test_policy.py` ([doc](TEST_POLICY.md)) | pure Python |
| `primer build`: directory and manifest modes, the drop lists, `always_include`, refusing `private/`, reproducibility | `test_build.py` ([doc](TEST_BUILD.md)) | pure Python |
| A leak detector, the indexing of `private/`, the zip or folder walk, `LeakConfig`, the leak exit codes | `test_leak.py` ([doc](TEST_LEAK.md)) | pure Python |
| The marker, the Stop check runner, the JSON decision, `primer hooks init` | `test_gate.py` ([doc](TEST_GATE.md)) | pure Python |
| The house style checker: a rule, an exemption, the baseline, the command line | `test_code_style.py` ([doc](TEST_CODE_STYLE.md)) | pure Python |
| This repository's Claude Code hooks and their installer | `test_claude_hooks.py` ([doc](TEST_CLAUDE_HOOKS.md)) | subprocess |
| The Claude Code plugin manifest, its hooks and the marketplace entry | `test_plugin_packaging.py` ([doc](TEST_PLUGIN_PACKAGING.md)) | pure Python |
| The DSH dispatcher that runs those hooks | `test_dsh_dispatch.py` ([doc](TEST_DSH_DISPATCH.md)) | pure Python |
| The rule that every test script has a document, and every document a script | `test_runbook_docs.py` ([doc](TEST_RUNBOOK_DOCS.md)) | pure Python |
| A builder shared by several test files: a policy text, a project folder, a zip | `helpers.py` ([doc](HELPERS.md)) | fixtures |
| Anything else | a new `tests/test_*.py`, its `TEST_*.md` here, and a row in this table, in the same change | |

## Kinds

- **Pure Python**: imports the module directly and builds what it needs in `tmp_path`. No network, no
  browser, no third-party package beyond pytest.
- **Subprocess**: runs real hook scripts with a JSON event on stdin, because their exit code and their
  stdout are the contract. The event points them at a temporary repository through
  `PRIMER_HOOK_REPO_ROOT`, and at a temporary state folder through `PRIMER_HOOK_STATE_DIR`.
- **Fixtures**: `helpers.py` is imported by the tests, not collected by pytest.

## Rules

- A new script ships with its document and its row here, in the same change. CI fails otherwise
  (`test_runbook_docs.py`), and so does the Stop gate, which runs `pytest`.
- Keep a document about **where** tests belong, what they need and what is not covered. Do not list the
  test functions; `grep "^def test_" tests/<file>` does that.
- A document opens with `# <script name>`, a blank line, then `> **Add tests here when:** ...`.
- When a behavior has no test, say so in the document's "Known gaps" instead of leaving it implied.
