# dsh — Primer's gate, for DeepSeek Harness sessions (experimental)

DeepSeek Harness does not read `~/.claude/settings.json`, so the hook in `hooks/` would never fire in a
DSH session. This folder is a DSH bundle that runs the same `primer gate` through
[`@deepseek-ai/dsh-hooks-claude-code`](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/experimental/hooks-claude-code/README.md),
which is an experimental release candidate — label this support as such and count the 1.0 soak from
v0.6.x.

| File | What it is |
|---|---|
| `lib/index.js` | the bundle entry: mounts the bridge with the `hooks.json` and plugin root next to it |
| `hooks.json` | the two events, running `python3 ${CLAUDE_PLUGIN_ROOT}/gate.py [--mark]` |
| `gate.py` | the launcher: runs `primer gate` from the installed package, and reports a missing package instead of blocking |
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
is the launcher from `scripts/gate.py` that reports a missing package and exits 0, and it runs by the
absolute path `${CLAUDE_PLUGIN_ROOT}/gate.py`, so the workspace is never on `sys.path`. `lib/index.js`
resolves that path from its own install location (`import.meta.url`), which is what makes the bundle
installable from git with no path in the patch.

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
