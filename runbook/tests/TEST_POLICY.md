# test_policy.py

> **Add tests here when:** changing how `.primer/policy.toml` is found, merged or validated, the schema and its defaults, the reserved tables, or the public `validate_table` / `validate_required` a companion package uses.

- **Kind:** pure Python. Each test writes one or more policy files under `tmp_path` and calls
  `load_policy()`; nothing is installed and no other module is involved.
- **Covers:** every key the policy leaves out gets its default; a policy is found from a folder below it;
  the nearest file wins key by key while a farther file supplies only what the nearer ones omit; no
  policy anywhere is an error rather than a pass; a misspelled key, an unknown section, a value of the
  wrong type, a list holding a non-string, a missing required key, an unknown detector,
  `window_min_distinct` above `window_lines`, and a `forbidden_terms` entry that is not implemented are
  all refused; broken TOML is an error; `build.mode` must be one of its known values; the engine version
  requirement is validated; a reserved table is carried through untouched and is not validated here,
  while a reserved name that is not a table is refused; `sandbox`, `format`, `style` and `names` are no longer accepted gate checks;
  `validate_table` and `validate_required` are importable and behave for a companion's own schema.
- **Not here:** what the leak guard then does with the parsed configuration (that is
  [TEST_LEAK.md](TEST_LEAK.md)), and how the gate uses the policy (that is [TEST_GATE.md](TEST_GATE.md)).
- **Known gaps:** a real companion package pinning a version is not present, so the engine requirement is
  checked for shape and comparison, not against an installed distribution. Merging is exercised with two
  files; a third level is implied by the same loop and is not written down separately.
