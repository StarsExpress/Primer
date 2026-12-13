# tools/dsh_hooks — Primer's hooks, for DeepSeek Harness sessions

DeepSeek Harness does not read `~/.claude/settings.json`, so the hooks in `tools/claude_hooks/` would
never fire in a DSH session. This folder is a DSH bundle that runs them through
[`@deepseek-ai/dsh-hooks-claude-code`](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/experimental/hooks-claude-code/README.md),
so a DSH session gets the same three things a Claude Code one does: a whole-file write checked
before it lands, an edited file checked after it lands, and the Stop gate with the cache cleanup.

| File | Tracked? | What it is |
|---|---|---|
| `dispatch.py` | yes | one command hook for every event; routes to `tools/claude_hooks/` and caps Stop blocks |
| `hooks.json` | yes | which events run, and the `${CLAUDE_PROJECT_DIR}` command that calls the dispatcher |
| `package.json` | yes | the bundle manifest; declares the bridge and the protocol as dependencies |
| `cordis.patch.example.yml` | yes | the row to insert, with `<REPO_ROOT>` placeholders |
| `cordis.patch.yml` | no | the same row with this checkout's absolute paths |
| `dist/*.tgz` | no | the packed bundle that `install_bundle` installs |
| `events.jsonl` | no | every event the bridge delivered, for checking the wiring |

## Install Or Reinstall

```bash
cd tools/dsh_hooks
cp -n cordis.patch.example.yml cordis.patch.yml   # first time: then replace <REPO_ROOT>
pnpm pack --pack-destination dist
```

Then, in DSH: `plugin_manager` `remove_bundle` `@local/primer-hooks` if it is already installed, and
`install_bundle` the new tarball in `dist/`. The hook config is read once when the plugin loads, so a
reinstall (or a DSH restart) is what makes an edited `hooks.json` take effect; `dispatch.py` is called
by absolute path, so editing it is immediate.

Installing this bundle adds a second row that mounts the same bridge package; the one already in the
profile keeps working, and both rows check whether the action concerns their own repository, so a
session in one repository is not gated by the other's rules.

## If The Wiring Breaks

Every hooked tool (`write`, `edit`) runs `dispatch.py` by absolute path, so a broken `dispatch.py` (a
wrong `REPO_ROOT`, a syntax error) takes those tools down with it: the hook cannot start, and the
tool call comes back with only the hook's error. The way out is `plugin_manager`, which is not on a
hook path: `remove_bundle` `@local/primer-hooks` unloads the bridge, fix the file, then
`install_bundle` the tarball again.

## Verify

Every delivered event is appended to `events.jsonl`. Write any file in the repository and look for a
`PreToolUse` / `PostToolUse` pair with `"tool": "write"`; the end of a run adds `"event": "Stop"`.

## Limits, And The One Deliberate Difference

- The bridge runs command hooks only, and reports `stop_hook_active: false` always, so the dispatcher
  caps the Stop gate itself: the first Stop may block, every later one is told to let the turn end,
  and only a pass resets the count. Counting an exit code would never fire here, because the gate
  always exits 0 and puts the block in its JSON; `dispatch.py` reads that decision instead.
- `transcript_path` is always `""` and `last_assistant_message` is omitted; these hooks read only
  `session_id`, `cwd`, `tool_name` and `tool_input`.
- Tool names are DSH ids (`write`, `edit`), not Claude Code's (`Write`, `Edit`, `MultiEdit`); there is
  no `MultiEdit` here, and the repository has no Bash hook to route.
- `SessionStart` in the bridge is partial: it can inject context, not read `initialUserMessage` or
  `watchPaths`. `session_snapshot.py` only writes the snapshot file, so it is unaffected.
