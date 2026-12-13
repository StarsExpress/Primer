# test_claude_hooks.py

> **Add tests here when:** changing a script in `tools/claude_hooks/`, or `tools/install_claude_hooks.py`: what a write is checked against, what the marker records, how the snapshot finds a Bash change, or how the Stop gate blocks.

- **Kind:** subprocess. Each test runs a real hook script with a JSON event on stdin (the exit code and the
  streams are the contract), pointed at a temporary repository through `PRIMER_HOOK_REPO_ROOT` and a
  temporary state folder through `PRIMER_HOOK_STATE_DIR`. The installer tests call `main()` with a patched
  `sys.argv` and a temporary settings file, so the owner's own settings are never read or written.
- **Covers:** a whole-file `Write` that adds a style violation is refused with exit 2 and the violation in
  stderr, and a clean one is allowed; a write to `tools/code_style_baseline.json` comes back as
  `permissionDecision: ask` rather than being written; a path outside the repository is ignored; an `Edit`
  is checked after it lands (exit 2 on a new violation); `post_write` records the repository-relative path
  in the session marker; `is_under_repo` is false outside the checkout; the snapshot notices a file changed
  after it was taken (the Bash case); the Stop gate blocks once with the failing check named and then only
  warns when `stop_hook_active` is set; a passing gate clears the marker and prints nothing; a session that
  changed nothing runs nothing; and the installer keeps foreign hooks, is idempotent, and `--remove` takes
  out only its own entries.
- **Not here:** the house style rules themselves ([TEST_CODE_STYLE.md](TEST_CODE_STYLE.md)), or the DSH
  routing of the same scripts ([TEST_DSH_DISPATCH.md](TEST_DSH_DISPATCH.md)).
- **Known gaps:** a real Claude Code session is not driven; the tests speak the hook protocol directly. The
  cache cleanup (`tools/claude_hooks/cache_files.py`) is exercised only through the gate's call, not by its
  own test, and the `Stop` timeout path is not exercised at all.
