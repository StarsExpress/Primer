# dsh — Primer's gate, for DeepSeek Harness sessions (experimental)

DeepSeek Harness does not read `~/.claude/settings.json`, so the hook in `hooks/` would never fire in a
DSH session. This folder is a DSH bundle that runs the same `primer gate` through
[`@deepseek-ai/dsh-hooks-claude-code`](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/experimental/hooks-claude-code/README.md),
which is an experimental release candidate — label this support as such and count the 1.0 soak from
v0.6.x.

| File | What it is |
|---|---|
| `lib/index.js` | the bundle entry: mounts the bridge with the `hooks.json` and plugin root next to it |
| `hooks.json` | the two events, running `python3 "${CLAUDE_PLUGIN_ROOT}/gate.py" [--mark]` |
| `gate.py` | the launcher: runs `primer gate` from the installed package, and exits 0 when the package is missing |
| `package.json` | the bundle manifest; declares the bridge and the protocol as dependencies |
| `cordis.patch.yml` | the row to insert, with no path in it — see below |

## Install

From a pinned tag or commit, without cloning:

```bash
# A tag, easy to read.
dsh plugin --profile web add "git+https://github.com/StarsExpress/Primer.git#v0.6.0&path:/dsh"

# A commit hash, which cannot move.
dsh plugin --profile web add "git+https://github.com/StarsExpress/Primer.git#<full-40-character-sha>&path:/dsh"
```

Then install it from the profile's Plugins page, or let `plugin_manager` do it. The bridge reads its hook
config once when the plugin loads, so a reinstall (or a DSH restart) is what makes an edited `hooks.json`
take effect.

The `primer` package must be importable by the `python3` the hook runs: install it for that interpreter,
the same as for the Claude Code hook.

## Why The Launcher, And Why It Runs By Absolute Path

`python3 -m primer gate` would search the working directory first, so a `primer.py` in the workspace the
agent edits would replace the guard, and a missing package would exit 1 with no Primer message. `gate.py`
is the launcher from `scripts/gate.py` that exits 0 when the package is missing, and it runs by the
absolute path `${CLAUDE_PLUGIN_ROOT}/gate.py`, so the workspace is never on `sys.path`. The path is
quoted, because the bridge substitutes `${CLAUDE_PLUGIN_ROOT}` as plain text and a space in the install
path would otherwise split it. `lib/index.js` resolves that path from its own install location
(`import.meta.url`), which is what makes the bundle installable from git with no path in the patch.

## Warnings Are Not Shown

The bridge logs a hook's `systemMessage` and does not surface it — the source says "not yet surfaced
(ignored)" — so in DSH the user never sees the message for a missing package, a check that did not run,
the same leak still being there, or the block cap being reached. A first `decision: block` is still
honored, so a real finding still stops the turn once — unless the state folder cannot be written, where
the gate can only warn: on DSH that warning is not shown either, so a real leak then neither stops the
turn nor appears. An unchecked run therefore looks clean: keep `primer leak` in CI as the last check, and
install `primer` for the `python3` the hook runs before relying on the gate here. Blocking on a check that
could not run would depart from INVARIANT 7, so this bundle documents the blind spot instead.

## Why The Patch Has No Path In It

The bridge reads `configPath` with `readFileSync`, so it needs an absolute path before any hook runs.
`lib/index.js` computes that path from its own location — `new URL('../hooks.json', import.meta.url)` —
and passes the same directory as `pluginRoot`, so `${CLAUDE_PLUGIN_ROOT}` resolves inside the installed
bundle. `projectDir` is left unset on purpose: the bridge then uses the session's workspace, so the hook
checks the repository the agent is working in rather than the one that built the bundle.

## The Row Id

The patch row is `primer-gate`, not `primer-hooks`; that id is already used by `tools/dsh_hooks/`, the
separate dev bridge that runs this repository's own hooks, and a profile with both installed must not
collide.
