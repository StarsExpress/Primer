# test_leak.py

> **Add tests here when:** changing a detector or its thresholds, the indexing of `private/`, the zip or folder walk, `LeakConfig`, the default target, or the leak guard's exit codes.

- **Kind:** pure Python. A temporary project (`helpers.make_project`) holds the `private/` files and
  whatever is about to "ship", and the tests call `collect_secrets` / `scan_members` / `find_leaks` or the
  CLI's `main`. No network, no third-party package.
- **Covers:** a clean deliverable has no findings; a `LEAK-CANARY:<id>` is found and an unknown canary is not; a
  byte-identical file is found and a changed one is not; a private file that is not text is still caught by
  its hash; a pasted block is found even when case and spacing differ, and a block shorter than the window
  is not; data with too few distinct lines is never indexed; a long line is found at the limit and not
  below it, and comment lines are not indexed as long lines; a line in `shared_lines` may appear on both
  sides; a detector switched off finds nothing; a shipped file with a private name is found in any folder;
  `basename_exempt` skips only the name check while the content is still scanned; `skip_private_names`
  removes a file from every detector; `mirror` finds a shipped file at the path a private file mirrors,
  including inside a wrapping folder; `LOCAL/` is never scanned; a private file with an unusual suffix is
  scanned by default and `skip_private_suffixes` is the explicit way out; a zip is checked like a folder; a
  missing target is an error; the exit codes are 0 clean, 1 leak, 2 no policy, 2 a wrong policy, 2 a
  missing `private/`, 2 a missing target; and the default target is the zip under `build.publish_dir`; the `leak_invariant` line is printed when the key is set and absent when it is empty.
- **Not here:** the policy schema and merging ([TEST_POLICY.md](TEST_POLICY.md)), or the gate's `leak`
  check and how its failure is phrased ([TEST_GATE.md](TEST_GATE.md)).
- **Known gaps:** a genuinely built delivery zip from a project's build step is not part of the suite; the
  fixtures build their own. Performance on a large `private/` is unmeasured, and Windows path separators are
  not exercised (the suite runs on macOS and Linux).
