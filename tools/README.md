# tools/ — what keeps Primer's own checkout honest

Dev-only, and deliberately not shipped: `pyproject.toml` finds packages under `src/` only, so nothing
in this folder reaches a project that pins Primer. The product is the policy engine and the leak guard
in `src/primer/`; everything here checks the repository that builds it.

| Piece | Run it as | What it does |
|---|---|---|
| `check_code_style.py` | `python -m tools.check_code_style` | eight house rules a formatter cannot see; old violations live in the baseline so only new ones fail |
| `code_style_baseline.json` | — | the violations already accepted; currently empty, which is the goal |
| `claude_hooks/` | registered, not run by hand | the write and stop hooks (`pre_write`, `post_write`, `session_snapshot`, `stop_gate`, `cache_files`) |
| `install_claude_hooks.py` | `python -m tools.install_claude_hooks` | writes pointers into the user-level Claude Code settings; `--remove` takes them out |
| `dsh_hooks/` | a DSH bundle | the same hooks in DeepSeek Harness; see [dsh_hooks/README.md](dsh_hooks/README.md) |
| `make_plugin_icon.py` | `python -m tools.make_plugin_icon` | redraws `.claude-plugin/icon.png` from shapes, with no image library |

## What Runs When

| Action | Hook | Effect |
|---|---|---|
| `Write` a `.py` file | `pre_write.py` | the whole file is checked before it lands; a new violation refuses the write |
| `Edit` a `.py` file | `post_write.py` | the file on disk is checked after the edit; a fragment cannot be judged before |
| any `Write` or `Edit` | `post_write.py` | notes the path, so the Stop gate knows the session changed something |
| a change made through Bash | `session_snapshot.py` | found by comparing the repository against the snapshot taken at session start |
| `Stop` | `stop_gate.py` | runs the style tool and `pytest`, once per change: blocks once, then only warns |
| `Stop` in DSH | `dsh_hooks/dispatch.py` | routes the event, and caps the Stop gate at one block the bridge cannot cap itself |

## The Appearance Check

Blusher is a sibling product with its own repository and release; this checkout uses it as a
development tool. `requirements-dev.txt` pins it by tag and CI runs `blusher check .`; nothing under
`src/primer/` imports it and the wheel does not carry it. `[tool.blusher]` in `pyproject.toml` keeps
lines at 120 and excludes `tests/`, whose fixture names are not this repository's to rename.

The Stop gate does not run it yet: one Stop hook should own the decision, and that is a later choice.

## Why Only These

A repository of this size can grow four groups of tooling: a code-style checker, a sandbox test runner
for slow browser tests, the agent hooks, and a bridge that runs those hooks in another harness. Three
are here. The fourth is not, and the reasons matter more than the list:

- **No sandbox runner.** The whole suite runs in seconds, with no browser, no network and no
  third-party service. Sharding it into cloud sandboxes would add an API key, a pinned SDK and a
  template to maintain in exchange for nothing measurable.
- **No `pre_bash` hook.** It exists where the owner forbids the model to run `git`, a deploy CLI or a
  database client. Primer has no such rule, so a Bash hook would have nothing to enforce.
- **No `session_start` hook.** That hook reprints a rules document into the context after a compaction.
  `CLAUDE.md` here is short and points at `runbook/`, so there is nothing large to restore.

The style checker also drops the DataFrame-naming rule some codebases add: Primer never imports
pandas, so the rule could never fire.

## Commands

```bash
python -m tools.check_code_style                      # the whole repository, against the baseline
python -m tools.check_code_style src/primer/gate.py   # one file
python -m tools.check_code_style --update-baseline    # accept the current state (owner's call)

python -m tools.install_claude_hooks                  # register the hooks for every project
python -m tools.install_claude_hooks --remove         # unregister them

python -m pip install -r requirements-dev.txt         # Blusher, the appearance check
blusher check .                                       # what CI's appearance job runs

python -m pytest -q                                   # the product's tests, which include these tools
```

## Two Rules That Keep This Honest

1. **The baseline only shrinks.** A violation that is already accepted may not come back, and an
   entry that no longer applies is reported as an error: the list cannot quietly rot.
2. **The hooks use the product, not a copy of it.** `stop_gate.py` runs `primer`-independent checks
   because this repository has no `.primer/policy.toml` and no `private/`; the leak guard stays the
   product, and the hooks never grow a second implementation of it.
