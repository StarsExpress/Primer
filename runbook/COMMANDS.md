# Commands

> **Load when:** you are about to install, test, check appearance, register the hooks, pack the DSH bundle, or build the wheel.

Run everything from the repository root. `python3` below means any Python 3.10 or newer; the interpreter
that runs the Stop hooks is the one that ran `tools/install_claude_hooks.py`.

## Everyday

```bash
python3 -m pytest -q                            # the whole suite, about 2 seconds
python3 -m pytest -q tests/test_gate.py         # one file
python3 -m pytest -q -k "blocks once"           # one test, by name
python3 -m pip install -r requirements-dev.txt  # Blusher and Contour, the dev-only checks
blusher check .                                 # the appearance check, whole repo
contour check --current                         # the branch you are on and HEAD

python3 -m primer build --root examples/minimal   # pack examples/minimal/dist/minimal.zip
python3 -m primer leak  --root examples/minimal   # check it

```

`blusher check .` and `python3 -m pytest -q` are what "done" means (INVARIANTS, "Working Rules"); the
repository's Stop hooks run them, and so does CI on a push to main and on a pull request. The Stop gate
reports a missing Blusher instead of blocking, so install the development requirements in the interpreter
that runs the hooks.

## The Version-Control Conventions

`.contour/policy.toml` states the trunk, the side branch, the commit, pull-request and merge rules, and
the `contour` skill reads it before a commit or a pull request. `.contour/FORMATS.md` holds this
repository's worked commit, merge and pull-request examples, which win over the ones the skill ships.
`requirements-dev.txt` pins the command by tag; nothing under `src/primer/` imports it and the wheel does
not carry it.

```bash
contour show                                    # the effective policy, defaults resolved
contour check                                   # the policy file itself
contour check --current                         # the branch you are on and HEAD
contour check --branch feat/x                   # one branch name
contour check --message draft.txt --as commit   # a message that is not a commit yet
contour check --sync                            # dev can fast-forward to main
```

CI judges a pull request in the `conventions` job; nothing runs `contour` locally unless you do. Exit 2
means the checks could not run — no repository, or a policy that cannot be used — and that is never a
clean result.

## Before Reporting Done

```bash
blusher check . && python3 -m pytest -q
```

Run them last, after your final edit. A `pytest` run afterwards puts the `__pycache__` folders back; the
Stop gate deletes them, a session with no hook (an MCP client) has to run the cleanup itself:

```bash
find . -name "__pycache__" -type d -exec rm -r {} + ; find . -name ".DS_Store" -delete
```

## The Claude Code Hooks

```bash
python3 -m tools.install_claude_hooks                      # write the user-level pointers
python3 -m tools.install_claude_hooks --remove             # take them out again
python3 -m tools.install_claude_hooks --python-path /path/to/python
```

The installer touches only its own entries and is idempotent. The Python it uses is the one the hooks
run, so it must be an interpreter with `pytest` installed.

## The Claude Code Plugin

```bash
claude plugin validate .                                        # the authoritative manifest check
claude plugin marketplace add StarsExpress/Primer               # from a shell
claude plugin install primer@primer
```

Inside a session it is two lines: `/plugin marketplace add StarsExpress/Primer` then
`/plugin install primer@primer`. The two steps install the same plugin on an older client, where the
one-line `--marketplace` form needs a newer version. The plugin needs the package for its engine, so
`pip install` above still applies.

## The DSH Bundle

```bash
cd tools/dsh_hooks
cp -n cordis.patch.example.yml cordis.patch.yml   # first time only; then replace <REPO_ROOT>
pnpm pack --pack-destination dist
```

Then, in DeepSeek Harness: `plugin_manager` `remove_bundle` `@local/primer-hooks` if it is already
installed, and `install_bundle` the tarball in `dist/`. Editing `tools/claude_hooks/*` needs no
reinstall; editing `hooks.json` or `dispatch.py` does. Detail: [`tools/dsh_hooks/README.md`](../tools/dsh_hooks/README.md).

## The Package

```bash
python3 -m pip install build twine
python3 -m build                # sdist and wheel into dist/
python3 -m twine check dist/*
python3 -m zipfile -l dist/*.whl | grep primer/templates/hooks
```

Without `build`: `python3 -m pip wheel . --no-deps --no-build-isolation -w dist`. `tools/` is not in the
wheel; the two hook-template files must be.

## Reading This Runbook Without Opening Everything

```bash
head -n 3 runbook/next_steps/*.md                 # what is decided and waiting
head -n 3 runbook/discussions/*.md                # what is still being discussed (never act)
grep -H "Load when" runbook/*.md                  # when each top-level file is worth reading
grep -H "Add tests here when" runbook/tests/*.md  # where a new test belongs
```
