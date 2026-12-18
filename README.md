<p align="center">
  <picture>
    <source srcset="assets/logo.svg" type="image/svg+xml">
    <img src="assets/logo.png" alt="Primer: a gold and maroon shield holding a pump bottle with a keyhole." width="200">
  </picture>
</p>

# 🧴Primer: Files Leak Guard Plugin

[![CI](https://github.com/StarsExpress/Primer/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/StarsExpress/Primer/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-3776AB)](https://www.python.org)
[![Version](https://img.shields.io/badge/version-0.4.0-blue)](https://github.com/StarsExpress/Primer/releases)

<!-- The version badge moves with primer/__init__.py's __version__. -->

> In makeup, primer is the first step: it fills pores and fine lines
> so the skin becomes smooth, and everything else sits on top.
> 
> This plugin does the same for a repo: it goes on before anything leaves, so the outside sees only intended surface.
> It lets you safely hand some of repo's directories to people who can't see the rest.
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

## See It In 10 Seconds

A private answer sits in `private/`, `primer build` packs `content/`, and the guard checks zip. No
install script, no service: [`examples/minimal/`](examples/minimal) is the whole thing.

```console
$ bash examples/minimal/run.sh
[primer build] built dist/minimal.zip (1 file)
[primer leak] invariant: Nothing from private/ may appear in the artifact
[primer leak] OK - no private/ content in the deliverable.
exit 0

planted private/answers.txt in dist/minimal.zip
[primer leak] FAIL - 2 leak(s):

  FILE LEAK   : shipped 'answers.txt' is identical to .../private/answers.txt
  CANARY LEAK : shipped 'answers.txt' holds the token LEAK-CANARY:demo-1234

Refusing to ship. Remove the leak or move the file out of the deliverable.
exit 1
```

> ☝️Transcript is trimmed: the guard also prints what it indexed and which target it walked.

## Dual Install

**As Claude Code plugin** — this carries the wiring, `PostToolUse` mark and `Stop` gate:

```
/plugin install primer --marketplace StarsExpress/Primer
```

**As Python package** — this carries the engine the plugin calls, pinned to a tag:

```bash
pip install "primer @ git+https://github.com/StarsExpress/Primer@v0.4.0"
```

> [!IMPORTANT]
> The plugin is the hook; the package is the policy engine and the leak guard. Install both. Without the
> package, hook says so on stderr and exits 0 instead of blocking, because a missing installation isn't a leak.

To try the package without choosing a version, leave the `@v0.4.0` off; pip then installs the tip of the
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

Primer answers three questions: which files are **internal forever**, what the **shipped artifact** may
contain, and how that artifact is **packed**.

| Path | May it ship? | How Primer knows |
|---|---|---|
| `private/` | never | Every file under it is indexed; the detectors compare the artifact against that index |
| `private/LOCAL/` | never, and it is not even indexed | A git-ignored scratch folder, for material you do not want hashed or printed |
| `content/` (`[build] source`) | yes, through `primer build` | The folder the archive is packed from |
| `dist/<zip>` | yes | The artifact `primer build` writes and `primer leak` checks |
| `.primer/policy.toml` | no | It is the rules themselves, and it stays in the private repository |

The build is configured too; every key has a default:

| Key | Default | What it means |
|---|---|---|
| `[build] source` | `content` | The folder the archive is packed from |
| `[build] mode` | `dir` | `dir` walks the source; `manifest` packs only the paths the manifest lists |
| `[build] manifest` | `""` | The list file for `manifest` mode, written relative to the source |
| `[build] always_include` | `[]` | Project-relative files added whether or not the walk or manifest names them, such as a license |
| `[build] drop_names` | `[".DS_Store", "__pycache__", ".pytest_cache", ".ruff_cache"]` | Names never packed |
| `[build] drop_suffixes` | `[".pyc", ".pyo"]` | Suffixes never packed |
| `[build] publish_dir` | `dist` | Where the archive is written |

The leak side has its own list, which is what makes `primer leak` a rule rather than a habit:

| Key | Default | What it means |
|---|---|---|
| `[leak] detectors` | `["canary", "file_hash", "window", "long_line"]` | Which comparisons are awake; `basename` and `mirror` are the other two |
| `[leak] skip_private_names` | `["readme.md", ".gitkeep", ".ds_store"]` | Private files that may exist without being indexed; compared in lower case |
| `[leak] skip_private_suffixes` | `[]` | Suffixes kept out of the text detectors |
| `[leak] basename_exempt` | `[]` | Private names a shipped file may reuse |
| `[leak] shared_lines` | `[]` | Lines allowed on both sides, such as a license header |
| `[leak] mirror` | `gold` → `data/` | Declares that `private/gold/X` is the artifact's `data/X` |

A project that packs `content/`, guards its private material, allows a shared import line, and receives
`report.pdf` under the same name as a private draft:

```toml
[delivery]
id = "release"            # Gate marker is filed under this.
zip = "release.zip"       # Artifact the outside receives.
leak_invariant = "Nothing from private/ may appear in the artifact"   # Printed, not enforced.

[build]
source = "content"        # The folder the archive is packed from.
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
> **Primer can build the artifact, and it can check one you built.** `primer build` packs `[build] source`
> into `dist/<zip>` and refuses anything under `private/`; `primer leak` does not care which step wrote the
> zip, so a build script of your own works exactly as well.

> [!NOTE]
> There is no glob filter over the repository. What may enter the archive is decided by the source folder,
> the two drop lists and `always_include`; what may be inside it is decided by the detectors.

## What's In The Box

It installs as a Python package, registers a `Stop` hook in the agent, and reads one policy file in the
project. Everything below is one of those parts.

| Piece | Command | What it does |
|---|---|---|
| Policy engine | — | Finds `.primer/policy.toml` upwards from where you are, merges the files, validates them |
| Build | `primer build` | Packs `[build] source` into `dist/<zip>`, honoring the drop lists, and refuses anything under `private/` |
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
primer build                            # Pack dist/<zip> from [build] source.
primer leak                             # Check the delivery zip named in the policy.
primer leak --target dist/delivery.zip  # Check any zip or folder.
```

When `[delivery] leak_invariant` is set, the report opens with it, so a failure names the rule it was
checking as well as the finding.

Default target is `[build] publish_dir` / `[delivery] zip`, so the common case needs no arguments.

| Exit code | Meaning |
|---|---|
| `0` | Clean |
| `1` | A finding matched: something in the artifact looks like private material |
| `2` | The guard never looked: no policy, a broken policy, no `private/`, no target |

> [!CAUTION]
> Codes `1` and `2` both mean **do not ship**. They differ in what to do next: `1` points at a finding
> to inspect, `2` at the guard itself, which never ran — so a green log proving nothing looked is not
> a clean result.

## Not Covered

Primer compares an artifact with what is under `private/`. That is a strong check for copied material
and a weak one for material that was reworked, and the weak side deserves to be stated as plainly as the
strong side.

It does **not** catch:

- **Rewritten text.** A paraphrase, a summary, or a sentence edited enough to break every window.
- **Translated text.** Windows are matched verbatim, so another language never matches.
- **Reflowed text.** A window is `window_lines` consecutive lines; rewrapping a paragraph into different
  line breaks is enough to defeat it, and `long_line` only fires on a single line of at least
  `long_line_chars` characters.
- **Images.** A screenshot, a scanned page, a chart with the answer drawn on it: the guard decodes bytes
  as UTF-8 text, and a PNG is not text.
- **Refactored code.** Renaming variables, extracting a function, changing indentation.
- **Unicode variants.** Full-width and half-width forms, composed and decomposed accents: the index is
  not normalized, so the same character in another form never matches.
- **Encoded data.** Base64, gzip, a compressed archive inside the artifact.
- **Small excerpts.** A shared sentence shorter than the thresholds, or a block with fewer than
  `window_min_distinct` distinct lines.
- **Anything that was never under `private/`.** A secret in an environment variable, in an agent's
  context, or in a file that was deleted before the build.
- **Git history.** Primer checks the artifact you point it at, not the repository it came from.

> [!IMPORTANT]
> A clean run means "no copied private material in this artifact", not "nothing private can be in it".
> Only the first claim is tested, and reading the second into it is how a guard becomes a false comfort.

## Stop Gate

A leak guard is useful only if nobody has to remember it. `primer gate` is registered by the project
itself in `.claude/settings.json`, reads Claude Code's hook JSON on stdin, and **always exits 0** with a
single JSON object as its decision.

- `PostToolUse` → `primer gate --mark` records that this session touched the project.
- `Stop` → `primer gate` runs the checks when the trigger says something changed.

| Key | Default | What it means |
|---|---|---|
| `[gate] checks` | `["leak", "pytest"]` | What a stop runs, in order, stopping at the first failure |
| `[gate] trigger` | `changed` | `changed` compares a fingerprint of the tree with the last pass; `marker` only notices the write tools; `always` runs every stop |
| `[gate] rebuild` | `true` | Also check a rebuild of the current tree, so a stale zip cannot hide a planted file |
| `[gate] leak_check` | `auto` | `auto` warns when there is nothing to check, `always` blocks, `never` skips |
| `[gate] timeout_seconds` | `540` | How long one check may run |

The fingerprint is every file's size and modification time, so a file moved by `cp`, `sed` or a script
counts as a change even though no write tool reported it. `[build] source` is always included, whatever
its folders are called, so `content/build/x.md` is not mistaken for a build output. The leak check then looks at two archives: the
artifact on disk, and a rebuild of the current tree in a temporary folder. Either one leaking blocks the
stop, which is what closes the stale-zip gap between "I built it" and "I edited the source".

A failing check blocks the stop **once per distinct failure**: it hashes what failed — the findings for
the leak guard, the failing test names for `pytest`, so a duration in the output cannot make the same
failure look new. A new finding blocks again while the same one only warns, and a session that keeps
producing new failures stops blocking after five blocks. A check that could not run — no built zip, no `private/` — warns
too: that is not a failure of the deliverable, but the report must say the check did not run. `pytest`
exiting 5 means "no tests collected", which is a skip rather than a failure.

> [!WARNING]
> The plugin calls `python3` from `PATH`, which in a virtual environment is usually not the interpreter
> that has `primer`. Edit `hooks/hooks.json` to point at that interpreter. Without it the hook reports
> which Python it ran in a `systemMessage` — loudly, but no leak check happens.

## CI And Pre-Commit

The guard does not need the Stop hook. Anything that can run a command can run it — point it at the
artifact, never at the repository, because the repository contains `private/` and every private file
would match itself.

GitHub Actions, after the build step:

```yaml
- run: pip install "primer @ git+https://github.com/StarsExpress/Primer@v0.4.0"
- run: primer leak
```

`primer leak` with no arguments reads `[build] publish_dir` / `[delivery] zip`. Name a folder with
`--target` when the artifact is not a zip.

Pre-commit, on the deliverable folder:

```yaml
# .pre-commit-config.yaml
repos:
  - repo: local
    hooks:
      - id: primer-leak
        name: primer leak
        entry: python3 -m primer leak --target content
        language: system
        pass_filenames: false
        always_run: true
```

## Companion Packages

A companion — a separate distribution for a specific kind of repository — imports Primer and keeps its
own tables in the same policy file:

```python
from primer.policy import REQUIRED, Policy, load_policy, validate_required, validate_table
from primer.leak import LeakConfig, find_leaks, scan_members
```

The dependency is one-way: a companion pins Primer by tag, and Primer never imports a companion or knows
one exists.

The tables a companion owns are read from the merged policy, never from one file:

- `policy.data["<table>"]` is the merge of every `.primer/policy.toml` found, the nearest file winning
  key by key. Validate that table, not the copy in a single file.
- Pass `policy.files[0]` as the `source` of `validate_table`. Errors then name the nearest policy file,
  even when the offending key came from a folder above it.
- `Policy` is frozen, but its nested tables are dicts: treat `data` as read-only, fill your own
  defaults and run your own semantic checks, then return your own object. Do not edit `policy.data`.

## Layout

```
src/primer/
  policy.py       `.primer/policy.toml`: find, merge, validate.
  leak.py         Six detectors and the zip/folder walk.
  gate.py         Stop hook, the marker, the hook template writer.
  cli.py          `primer` command.
  build.py        `primer build`: pack the artifact, refuse `private/`, stay reproducible.
  templates/       What `primer hooks init` copies, and what that gate template says.

commands/          `/primer:leak`.
scripts/           Plugin's gate launcher, which calls the installed package.
examples/minimal/  A runnable demo: a clean build, then a planted leak.

.claude-plugin/    Claude Code plugin manifest and the marketplace entry.
hooks/             Plugin's hook wiring.
tools/             What checks this repository, never shipped: see tools/README.md.
.contour/          The version-control conventions, their worked examples and the pull-request template.
requirements-dev.txt  Blusher and Contour, pinned by tag: the checks CI runs, never shipped.
runbook/           Docs an agent reads on demand: start at runbook/README.md.

tests/             One file per piece; no network, no third-party test dependency beyond pytest.
```

`.claude-plugin/`, `hooks/`, `commands/` and `scripts/` are the Claude Code plugin. They carry wiring
only: the engine stays in `src/primer/`, and the plugin says so when the package is missing.

`tools/` is not in the package (`setuptools` finds packages under `src/` only). It holds this
repository's Claude Code hooks, the helper that calls Blusher for the write hooks, and the DSH bundle
that runs them — [`tools/README.md`](tools/README.md) has the details and the reasons. Blusher itself is
a sibling product pinned in `requirements-dev.txt`; nothing in `src/primer/` imports it and the wheel
does not carry it. Nothing here is a product: the leak guard stays the product, and the hooks check this
repository's own code instead of shipping anything.

`runbook/` is the other half of "not in the package": it is the written procedure an agent follows
([`runbook/README.md`](runbook/README.md) is the entry point).
`INVARIANTS.md` carries the working rules, `ARCHITECTURE.md` the shape of the system and its Mermaid
diagrams, `tests/` one page per test script, and `discussions/` → `next_steps/` the two phases a piece of
work moves through before it is built and its plan file is deleted.

## License

[MIT.](LICENSE)
