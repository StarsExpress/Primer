# 🧴Primer — Files Leak Guard

[![CI](https://github.com/StarsExpress/Primer/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/StarsExpress/Primer/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-3776AB)](https://www.python.org)
[![Version](https://img.shields.io/badge/version-0.1.0-blue)](https://github.com/StarsExpress/Primer/releases)

<!-- The version badge moves with primer/__init__.py's __version__. -->

> A plugin for a repository that hands some of its directories to people who can't see the rest.
>
> Primer is the first step of makeup: it fills pores and fine lines so the skin becomes
> smooth, and everything else sits on top.
> 
> This plugin does the same for a repo: it goes on before anything leaves, so the outside sees only intended surface.
> 
> **Difference is what happens to a flaw: makeup covers it. Primer refuses to ship it.**

## Primer Is Born For

Most of a private repository is nobody's business but its owner's.
However, some directories may have to be sent to people who are outside the repo.

The first time you arrange that, it looks contradictory, because three conditions must hold at once:

- Repository stays private.
- Some of its subdirectories are sent to recipients who can't see the repo.
- **Those recipients must never learn that other subdirectories exist.**

> [!NOTE]
> You might ask: "Why not two repositories?" Indeed, two repositories look cleaner, but the private
> side and the public side are one piece of logic: what the private side holds will constrain what the
> public side may contain, files keep changing sides, and only a checkout holding both can answer "did this leak?"
>
> Splitting them turns that answer into a manual sync with no test behind it, so the
> whole team works in one repository and only the artifact ever leaves it.

With agents writing and editing files, these three conditions have to be
**enforced by a machine rather than trusted to an agent's own care.**

So this is Primer — the rules for that one boundary, and a check that runs at the moment a change is made:

1. **Fail closed.** No policy, an unknown key, a wrong type, a missing `private/` or a missing target is an error, never a pass. A check that could not run says so; it is never reported as clean.

2. **Engine is shared. Values belong to project.** Rules live in the code. Values that change — which detectors, which thresholds, which files — live in each project's `.primer/policy.toml`.

3. **Pin what guards you.** A project pins a tagged version, so last line of defense never changes unannounced.

## Install

A project pins a tag:

```bash
pip install "primer @ git+https://github.com/StarsExpress/Primer@v0.1.0"
```

To try it out without choosing a version, leave the `@v0.1.0` off; pip then installs the tip of the
default branch. Run it again with `--upgrade` to move to a newer tip, because pip treats an installed
direct reference as satisfied:

```bash
pip install "primer @ git+https://github.com/StarsExpress/Primer"
```

> [!NOTE]
> Primer is not on PyPI. The tagged form is the one to keep in a project, so the guard changes only when
> you decide it should.

Python 3.10 or newer, standard library only. On 3.10, `tomli` is installed as the TOML reader; on 3.11
and newer the standard `tomllib` is used instead, which is what the 3.10 leg of CI exists to prove.

> [!WARNING]
> The versionless form installs whatever `main` is at that moment. It is for a first look, never for a
> project: a guard that moves under you cannot be reasoned about, and a project that silently picks up a
> new detector will one day block on data it already shipped.

## What Each Directory May Hold

Primer answers two questions: which files are **internal forever**, and what the **shipped artifact**
may contain. Everything in between is your build's business.

| Path | May it ship? | How Primer knows |
|---|---|---|
| `private/` | never | Every file under it is indexed; the detectors compare the artifact against that index |
| `private/LOCAL/` | never, and it is not even indexed | A git-ignored scratch folder, for material you do not want hashed or printed |
| `dist/<zip>` | yes | Artifact `primer leak` checks by default (`[build] publish_dir` + `[delivery] zip`) |
| `.primer/policy.toml` | no | It is the rules themselves, and it stays in the private repository |

One exception list per project is all you write; everything else has a default:

| Key | Default | What it means |
|---|---|---|
| `[leak] detectors` | `["canary", "file_hash", "window", "long_line"]` | Which comparisons are awake; `basename` and `mirror` are the other two |
| `[leak] skip_private_names` | `["readme.md", ".gitkeep", ".ds_store"]` | Private files that may exist without being indexed; compared in lower case |
| `[leak] skip_private_suffixes` | `[]` | Suffixes kept out of the text detectors |
| `[leak] basename_exempt` | `[]` | Private names a shipped file may reuse |
| `[leak] shared_lines` | `[]` | Lines allowed on both sides, such as a license header |
| `[leak] mirror` | `gold` → `data/` | Declares that `private/gold/X` is the artifact's `data/X` |

A project that guards its private material, allows a shared import line, and receives `report.pdf` under
the same name as a private draft:

```toml
[delivery]
id = "release"            # Gate marker is filed under this.
zip = "release.zip"       # Artifact the outside receives.

[build]
publish_dir = "dist"      # Where that artifact is built.

[leak]
detectors = ["canary", "file_hash", "window", "long_line", "basename", "mirror"]
private_dir = "private"
skip_private_names = ["readme.md", ".gitkeep", ".ds_store"]
basename_exempt = ["report.pdf"]
shared_lines = ["import numpy as np"]
mirror = { private_subdir = "gold", prefix = "data/" }
```

> [!IMPORTANT]
> **Primer checks an artifact; it doesn't build one.** Nothing here assembles the deliverable: your build
> script decides what goes into the zip, and `primer leak` is what says whether that decision was safe.

> [!NOTE]
> There is no per-directory allowlist and no glob filter. Two controls are index (`private/`)
> and artifact check, joined by detectors above; anything else that decides what a folder may
> contain belongs to build script, not to Primer.

> [!WARNING]
> These keys are accepted and validated but read by nothing yet: `[build] mode`, `manifest`,
> `always_include`, `drop_names`, `drop_suffixes`, and `[gate] leak_check`. They are the schema for the
> build that will use them. Setting them is legal, and a clean run does not mean they ran.

## What's In The Box

It installs as a Python package, registers a `Stop` hook in the agent, and reads one policy file in the
project. Everything below is one of those three parts.

| Piece | Command | What it does |
|---|---|---|
| Policy engine | — | Finds `.primer/policy.toml` upwards from where you are, merges the files, validates them |
| Leak guard | `primer leak` | Indexes everything under `private/` and checks a built zip or folder against it |
| Stop gate | `primer gate` | Claude Code hook: runs the policy's checks once per change, blocks once on failure |
| Hook template | `primer hooks init` | Writes `.primer/hooks/` and, if absent, `.claude/settings.json` |

## Leak Guard

Six detectors; a project turns on what suits its data.

| Detector | It fires when |
|---|---|
| `canary` | A verbatim `LEAK-CANARY:<id>` from a private file appears in a shipped file |
| `file_hash` | A shipped file is byte-identical to a private file |
| `window` | A run of consecutive private lines appears in a shipped file (a pasted block) |
| `long_line` | One long private line appears in a shipped file (a pasted answer) |
| `basename` | A shipped file has the same name as a private file |
| `mirror` | A shipped file sits where a private file says it mirrors: `private/gold/X` as `data/X` |

```bash
primer leak                             # Delivery zip named in the policy.
primer leak --target dist/delivery.zip  # Any zip or folder.
```

Default target is `[build] publish_dir` / `[delivery] zip`, so the common case needs no arguments.

| Exit code | Meaning |
|---|---|
| `0` | Clean |
| `1` | A leak was found |
| `2` | The guard could not run: no policy, a broken policy, no `private/`, no target |

> [!CAUTION]
> Code `2` means **do not ship**, exactly as code `1` does. It is not a warning and not a "nothing to
> check". **It is the guard telling you it never looked.**

## Stop Gate

A leak guard is useful only if nobody has to remember it. `primer gate` is registered by the project
itself in `.claude/settings.json`, reads Claude Code's hook JSON on stdin, and **always exits 0** with a
single JSON object as its decision:

- `PostToolUse` → `primer gate --mark` records that this session touched the project.
- `Stop` → `primer gate` runs `[gate] checks`, once per change.

A failing check blocks the stop **once** (the next stop only warns, so nothing can loop). A check that
could not run — no built zip, no `private/` — warns and never blocks: that is not a failure of the deliverable,
but the report must say the check did not run.

> [!NOTE]
> `format`, `style` and `names` are accepted in `[gate] checks` but skipped: those engines are not part
> of this build, and the gate says so instead of pretending they ran.

## Companion Packages

A companion — a separate distribution for a specific kind of repository — imports Primer and keeps its
own tables in the same policy file:

```python
from primer.policy import REQUIRED, Policy, load_policy, validate_required, validate_table
from primer.leak import LeakConfig, find_leaks, scan_members
```

The dependency is one-way: a companion pins Primer by tag, and Primer never imports a companion or knows
one exists.

## Layout

```
src/primer/
  policy.py    .primer/policy.toml: find, merge, validate
  leak.py      the six detectors and the zip/folder walk
  gate.py      the Stop hook, the marker, the hook template writer
  cli.py       the `primer` command
  templates/   what `primer hooks init` copies (and what that gate template says)
tools/         what checks this repository, never shipped: see tools/README.md
runbook/       the docs an agent reads on demand: start at runbook/README.md
tests/         one file per piece; no network, no third-party test dependency beyond pytest
```

`tools/` is not in the package (`setuptools` finds packages under `src/` only). It holds the house style
check (`python -m tools.check_code_style`), this repository's Claude Code hooks and the DSH bundle that
runs them — [`tools/README.md`](tools/README.md) has the details and the reasons. Nothing there is a product: the leak guard stays the product, and the hooks check this
repository's own code instead of shipping anything.

`runbook/` is the other half of "not in the package": it is the written procedure an agent follows
([`runbook/README.md`](runbook/README.md) is the entry point).
`INVARIANTS.md` carries the working rules, `ARCHITECTURE.md` the shape of the system and its Mermaid
diagrams, `tests/` one page per test script, and `discussions/` → `next_steps/` the two phases a piece of
work moves through before it is built and its plan file is deleted.
