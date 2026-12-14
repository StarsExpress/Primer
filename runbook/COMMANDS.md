# Commands

> **Load when:** you are about to install, test, check style, register the hooks, pack the DSH bundle, or build the wheel.

Run everything from the repository root. `python3` below means any Python 3.10 or newer; the interpreter
that runs the Stop hooks is the one that ran `tools/install_claude_hooks.py`.

## Everyday

```bash
python3 -m pytest -q                            # the whole suite, about 2 seconds
python3 -m pytest -q tests/test_gate.py         # one file
python3 -m pytest -q -k "blocks once"           # one test, by name
python3 -m tools.check_code_style               # the house style, whole repo, against the baseline
python3 -m tools.check_code_style src/primer/gate.py

python3 -m pip install -r requirements-dev.txt  # Blusher, the appearance check (dev only)
blusher check .                                 # the same check the CI appearance job runs

python3 -m primer build --root examples/minimal   # pack examples/minimal/dist/minimal.zip
python3 -m primer leak  --root examples/minimal   # check it

python3 -m tools.make_plugin_icon                 # redraw .claude-plugin/icon.png
```

Both commands are what "done" means (INVARIANTS, "Working Rules"); the repository's Stop hooks run them,
and so does CI on every push. CI also runs `blusher check .` in an `appearance` job on a pull request; the
local Stop gate does not, so a clean local gate can still fail that job until the Stop gate is wired.

## Before Reporting Done

```bash
python3 -m tools.check_code_style && python3 -m pytest -q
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
claude plugin install primer --marketplace StarsExpress/Primer  # from a shell
```

Inside a session it is one line: `/plugin install primer --marketplace StarsExpress/Primer`. The plugin
needs the package for its engine, so `pip install` above still applies.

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
