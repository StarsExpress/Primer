# test_claude_hooks.py

> **Add tests here when:** changing a script in `tools/claude_hooks/`, or `tools/install_claude_hooks.py`: what a write is checked against, what the marker records, how the snapshot finds a Bash change, or how the Stop gate blocks.

- **Kind:** subprocess. Each test runs a real hook script with a JSON event on stdin (the exit code and the
  streams are the contract), pointed at a temporary repository through `PRIMER_HOOK_REPO_ROOT` and a
  temporary state folder through `PRIMER_HOOK_STATE_DIR`. The appearance checks run against a stand-in
  `blusher` package placed on `PYTHONPATH`, so the suite does not need the real tool installed. The
  installer tests call `main()` with a patched `sys.argv` and a temporary settings file, so the owner's own
  settings are never read or written.
- **Covers:** a whole-file `Write` that adds an appearance finding is refused with exit 2 and the finding in
  stderr, and a clean one is allowed; a path outside the repository is ignored; an `Edit` is checked after
  it lands (exit 2 on a finding); `post_write` records the repository-relative path in the session marker;
  `is_under_repo` is false outside the checkout; the snapshot notices a file changed after it was taken
  (the Bash case); the default Stop checks run `blusher check .` before `pytest`; the Stop gate blocks once
  with the failing check named and then only warns when `stop_hook_active` is set; a passing gate clears
  the marker and prints nothing; a check whose probe fails is reported as "did not run" with a
  `systemMessage` and clears the marker without blocking; a session that changed nothing runs nothing; an install
  writes the `--primer-hook` marker on every command, and `--remove` takes out an entry written from a
  checkout that has since moved; and the installer keeps foreign hooks, is idempotent, and `--remove`
  takes out only its own entries.
- **Not here:** the appearance rules themselves (they are Blusher's, tested in its own repository), or the
  DSH routing of the same scripts ([TEST_DSH_DISPATCH.md](TEST_DSH_DISPATCH.md)).
- **Known gaps:** the write hooks' behaviour when Blusher is absent is not exercised (the stand-in is always
  present); a real Claude Code session is not driven; the cache cleanup (`tools/claude_hooks/cache_files.py`)
  is exercised only through the gate's call, not by its own test; the `Stop` timeout path is not exercised.
