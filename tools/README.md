# tools/ — what keeps Primer's own checkout honest

Dev-only, and deliberately not shipped: `pyproject.toml` finds packages under `src/` only, so nothing
in this folder reaches a project that pins Primer. The product is the policy engine and the leak guard
in `src/primer/`; everything here checks the repository that builds it.

| Piece | Run it as | What it does |
|---|---|---|
| `claude_hooks/` | registered, not run by hand | the write and stop hooks (`pre_write`, `post_write`, `session_snapshot`, `stop_gate`, `cache_files`) and `appearance.py`, the helper that calls Blusher |
| `install_claude_hooks.py` | `python -m tools.install_claude_hooks` | writes pointers into the user-level Claude Code settings; `--remove` takes them out |
| `dsh_hooks/` | a DSH bundle | the same hooks in DeepSeek Harness; see [dsh_hooks/README.md](dsh_hooks/README.md) |
| `make_plugin_icon.py` | `python -m tools.make_plugin_icon` | redraws `.claude-plugin/icon.png` from shapes, with no image library |

## What Runs When

| Action | Hook | Effect |
|---|---|---|
| `Write` a `.py` file | `pre_write.py` | Blusher checks the whole content before it lands; a finding refuses the write |
| `Edit` a `.py` file | `post_write.py` | Blusher checks the file on disk after the edit; a fragment cannot be judged before |
| any `Write` or `Edit` | `post_write.py` | notes the path, so the Stop gate knows the session changed something |
| a change made through Bash | `session_snapshot.py` | found by comparing the repository against the snapshot taken at session start |
| `Stop` | `stop_gate.py` | runs `blusher check .` and `pytest`, once per change: blocks once, then only warns; a missing Blusher warns instead |
| `Stop` in DSH | `dsh_hooks/dispatch.py` | routes the event, and caps the Stop gate at one block the bridge cannot cap itself |

## The Appearance Check

Blusher is a sibling product with its own repository and release; this checkout uses it as its only
appearance checker. `requirements-dev.txt` pins it by tag, CI runs it in the `appearance` job, and the
write hooks and the Stop gate call it. Nothing under `src/primer/` imports it and the wheel does not
carry it.

`[tool.blusher]` in `pyproject.toml` keeps lines at 120. A path-scoped override keeps four rules off
for `tests/` — `type-hints`, `abbreviation`, `constants-above-functions` and `statement-wall` — because
pytest owns its fixture names and a test has no signature to hint. The other rules still apply.

The rules are Blusher's versioned promise: changing one is a Blusher release and a tag bump here, not an
edit in this repository.

## Why Only These

A repository of this size can grow four groups of tooling: an appearance checker, a sandbox test runner
for slow browser tests, the agent hooks, and a bridge that runs those hooks in another harness. The
appearance checker is Blusher's, its own product pinned elsewhere; the hooks and the bridge are here.
The rest is not, and the reasons matter more than the list:

- **No sandbox runner.** The whole suite runs in seconds, with no browser, no network and no
  third-party service. Sharding it into cloud sandboxes would add an API key, a pinned SDK and a
  template to maintain in exchange for nothing measurable.
- **No `pre_bash` hook.** It exists where the owner forbids the model to run `git`, a deploy CLI or a
  database client. Primer has no such rule, so a Bash hook would have nothing to enforce.
- **No `session_start` hook.** That hook reprints a rules document into the context after a compaction.
  `CLAUDE.md` here is short and points at `runbook/`, so there is nothing large to restore.


## Commands

```bash
python -m pip install -r requirements-dev.txt         # Blusher, the appearance check
blusher check .                                       # the whole repository
blusher check src/primer/gate.py                      # one file

python -m tools.install_claude_hooks                  # register the hooks for every project
python -m tools.install_claude_hooks --remove         # unregister them

python -m pytest -q                                   # the product's tests, which include these tools
```

## Two Rules That Keep This Honest

1. **The rule set lives in Blusher.** It is pinned by tag, and a rule change is a Blusher release
   followed by a deliberate bump here; there is no local copy and no baseline.
2. **The hooks use the product, not a copy of it.** `stop_gate.py` runs `primer`-independent checks
   because this repository has no `.primer/policy.toml` and no `private/`; the leak guard stays the
   product, and the hooks never grow a second implementation of it.
