# test_build.py

> **Add tests here when:** changing `primer build`, any `[build]` key, or what the archive refuses to contain.

- **Kind:** pure Python. Each test writes a small project into `tmp_path`, builds a real zip, and opens it.
- **Covers:** directory mode packs the source and drops the names and suffixes in the drop lists;
  `always_include` adds a file from the project root; manifest mode packs only the listed paths, and an
  entry that does not exist is an error rather than a skip, as is a manifest that is not UTF-8 or a
  manifest entry or `always_include` that resolves outside the project; a file under `private/` is refused even when
  a key names it; a symlink is refused, including one named by `always_include`; an archive name that is not UTF-8 is refused; an empty source is an error; two builds of the same tree are byte-identical; the
  command returns 0 and reports the archive, and 2 when the source is missing.
- **Not here:** the leak guard's check of what was built ([TEST_LEAK.md](TEST_LEAK.md)), or how the
  policy file is found and validated ([TEST_POLICY.md](TEST_POLICY.md)).
- **Known gaps:** symlinks and non-UTF-8 file names are not exercised, and neither is a tree large
  enough to need zip64.
