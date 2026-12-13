# helpers.py

> **Add tests here when:** a test needs a policy file, a project folder, a zip, or text that is long enough to trip a detector, and that setup would otherwise be copied into a third file.

- **Kind:** fixtures. `pytest` does not collect this file (it does not start with `test_`); the other test
  files import it directly.
- **Covers:** `MINIMAL_POLICY`, the shortest policy that validates; `write_policy()`, which creates
  `.primer/policy.toml` under a folder; `leak_policy()`, which adds a `[leak]` table to it;
  `make_project()`, which builds `private/`, `deliverable/` and the policy in one call; `secret_lines()`,
  which makes `count` different long lines; `write_lines()`; and `zip_folder()`, which zips a folder the
  way a built deliverable is zipped.
- **Not here:** any assertion. A helper that asserts is a test, and belongs in one of the files above.
- **Known gaps:** nothing is checked about the helpers themselves, so a change to the policy schema that
  adds a required key surfaces as every test failing at once. That is intended: one required key cannot
  be added to the schema without updating the one place that writes the minimal policy.
