# test_dsh_dispatch.py

> **Add tests here when:** changing `tools/dsh_hooks/dispatch.py`: which event goes to which script, how a block is recognised, or the cap on consecutive Stop blocks.

- **Kind:** pure Python. The dispatcher is imported and its pure functions are called with event
  dictionaries; nothing is spawned and no DSH profile is touched.
- **Covers:** `SessionStart` routes to the snapshot script, a `write` to the pre-write hook and an `edit`
  to the post-write hook, a `bash` call to nothing, and `Stop` to the gate; `output_blocks()` recognises a
  block from exit code 2 or from `{"decision": "block"}` and ignores plain output and a clean exit;
  `next_block_count()` counts a block, holds the counter while a forced warning is printed, and resets to
  zero once the gate passes — the property that stops a warning from letting the next Stop block again.
- **Not here:** what the scripts themselves do ([TEST_CLAUDE_HOOKS.md](TEST_CLAUDE_HOOKS.md)); the routing
  test only checks the path picked.
- **Known gaps:** the dispatcher's stdin loop (`main`) is not driven end to end in the suite; it is verified
  by hand against the installed bundle, and its parts are the three functions above. A real bridge session
  is not part of CI.
