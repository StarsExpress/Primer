# Architecture

> **Load when:** you are about to change `src/primer/`, or you need the shape of the system before deciding where a change belongs.

Primer is a plugin for a repository that hands part of itself to people who cannot see the rest. It
keeps what may leave, what must never leave, and a gate that says so at the moment a change is made.
Everything it does is standard library only.

## Two Boundaries

The repository boundary is the only one that ships anything; the product boundary is why `tools/`
exists but is never installed.

```mermaid
flowchart LR
    subgraph internal["private repository, invisible to the outside"]
        private["private/<br/>material that must never leave"]
        source["content/<br/>what the outside receives"]
        policy[".primer/policy.toml<br/>what may leave"]
    end

    zip["dist/delivery.zip<br/>the one boundary that matters"]
    outside["the outside"]

    source --> zip --> outside
    private -.->|must never reach| zip
    policy -.->|decides| zip
```

## Modules

| Module | Holds | Used by |
|---|---|---|
| `policy.py` | finding, merging and validating `.primer/policy.toml`; the schema, the reserved tables, `REQUIRED` | `leak.py`'s config, `gate.py`, the CLI, a companion package |
| `leak.py` | the six detectors; indexing `private/`; walking a zip or folder; the exit codes | the CLI's `leak`, the gate's `leak` check, a companion package |
| `gate.py` | the marker, the check runner, the JSON decision, and the `hooks init` template writer | the CLI's `gate` and `hooks init` |
| `build.py` | packing `[build] source` into the delivery zip: the walk or manifest, the drop lists, the `private/` refusal, a reproducible archive | the CLI's `build` |
| `cli.py` | argument parsing only; imports `primer.gate` inside the commands so `primer leak` stays light | the `primer` command |

```mermaid
flowchart LR
    cli["primer<br/>cli.py"]
    policy["policy.py<br/>find, merge, validate"]
    leak["leak.py<br/>index private, check target"]
    gate["gate.py<br/>marker, checks, template"]
    build["build.py<br/>pack the artifact"]
    companion["a companion package<br/>pins Primer by tag"]

    cli --> policy
    cli --> leak
    cli --> gate
    cli --> build
    build --> policy
    gate --> policy
    gate --> leak
    companion --> policy
    companion --> leak
```

The companion arrows are one-way on purpose: a companion imports Primer, Primer never imports a
companion and does not know one exists (INVARIANT 10).

## Policy Resolution

`.primer/policy.toml` is looked up from the folder the command runs in and every folder above it. The
nearest file wins **key by key**; a farther file supplies only the keys the nearer ones leave out.
Every key has a default except the two marked required, so a policy file may be six lines long.

```mermaid
flowchart TD
    start["start folder"] --> here{"a .primer/policy.toml here?"}
    here -->|yes| take["read it"]
    here -->|no| parent["go one folder up"]
    parent --> here
    take --> merge["merge outward<br/>the nearer file wins key by key"]
    merge --> validate{"validate"}
    validate -->|"unknown key, unknown table, wrong type, missing required, broken TOML"| error["PolicyError: stop"]
    validate -->|ok| ready["Policy: root, data, files"]
```

Validation is where the design is opinionated: a typo such as `[leka]` stops the run instead of
silently doing nothing (INVARIANT 2). The one exception is the five reserved tables, whose contents
Primer carries through untouched so a companion can validate them against its own schema (INVARIANT 3).

| Table | Validated here? | Holds |
|---|---|---|
| `delivery` | yes | `id` and `zip` (both required), plus `leak_invariant`, which `primer leak` prints, and `engine` |
| `build` | yes | `mode` (`dir` or `manifest`), the source folder, the publish folder, the drop lists |
| `leak` | yes | which detectors, their thresholds, and the skip and exemption lists |
| `gate` | yes | `checks`, `leak_check`, `timeout_seconds` |
| `runbook`, `hooks`, `git_hooks`, `sandbox`, `canvas` | no | whatever a companion defines; a key inside them is never read here |

## The Leak Guard

`private/` is read once and indexed; a built zip or folder is then compared against that index. The
index is built from every file outside `LOCAL/` whose name is not in `skip_private_names`, and a file is
treated as text whenever it decodes as UTF-8, whatever its suffix.

```mermaid
flowchart LR
    private["private/<br/>minus LOCAL/ and skip_private_names"] --> secrets["Secrets<br/>canaries, hashes, line windows,<br/>long lines, names, mirrored paths"]
    target["a built zip or folder"] --> walk["iter_target"]
    secrets --> scan["scan_members"]
    walk --> scan
    scan --> findings{"findings?"}
    findings -->|none| clean["exit 0"]
    findings -->|some| found["exit 1: do not ship"]
    unreadable["no policy, no private/, no target"] --> broken["exit 2: could not run"]
```

| Detector | Fires when | Bounded by |
|---|---|---|
| `canary` | a verbatim `LEAK-CANARY:<id>` from a private file appears in a shipped file | — |
| `file_hash` | a shipped file is byte-identical to a private file | — |
| `window` | a run of `window_lines` consecutive private lines appears, with at least `window_min_distinct` distinct lines | `window_lines`, `window_min_distinct` |
| `long_line` | one private line of at least `long_line_chars` characters appears | `long_line_chars`, `shared_lines` |
| `basename` | a shipped file has the same name as a private file | `basename_exempt` |
| `mirror` | a shipped file sits where a private file mirrors it: `private/<subdir>/X` is shipped as `<prefix>X` | `mirror.private_subdir`, `mirror.prefix` |

A finding is one of `PATH LEAK`, `FILE LEAK`, `CANARY LEAK`, `CONTENT LEAK` or `LINE LEAK`, and carries
the private file and the shipped member it matched. The CLI prints them and exits 1; a target that is
missing, a `private/` that is missing, or a policy that does not load exits 2 (INVARIANT 5).

## The Build

`primer build` writes the artifact `primer leak` then checks. The archive is
`[build] publish_dir / [delivery] zip`; members are sorted and stamped `1980-01-01`, so two builds of the
same tree are byte-identical and a rebuild cannot hide a content change behind new metadata.

```mermaid
flowchart LR
    source["[build] source"] --> mode{"mode"}
    mode -->|dir| walk["every file under it"]
    mode -->|manifest| listed["only the listed paths"]
    walk --> drops["drop names and suffixes"]
    listed --> drops
    drops --> guard{"under private/?"}
    guard -->|yes| stop["BuildError: nothing written"]
    guard -->|no| archive["dist/delivery zip<br/>sorted, fixed timestamp"]
```

`always_include` adds project-relative files the walk or the manifest would miss, such as a license, and
is refused if it names anything under `private/`. A manifest entry that does not exist is an error, never
a silent skip: a build that quietly ships less than the list says is a build you cannot trust.

## The Gate

`primer gate` is what a project's own `.claude/settings.json` calls. It reads Claude Code's hook JSON
on stdin, and it **always exits 0** with a single JSON object as its decision; the block is in the
JSON, not in the exit code. Two entry points:

- `primer gate --mark` (`PostToolUse`) records that this session touched the project.
- `primer gate` (`Stop`) runs `[gate] checks` when the trigger says the project changed.

```mermaid
flowchart TD
    post["PostToolUse<br/>primer gate --mark"] --> marker["marker file<br/>session + delivery id"]
    stop["Stop<br/>primer gate"] --> trigger{"trigger"}
    trigger -->|changed| fingerprint["fingerprint of the tree<br/>size and mtime of every file"]
    trigger -->|marker| has{"marker?"}
    trigger -->|always| checks["run the checks in order<br/>stop at the first failure"]
    fingerprint -->|same| quiet["say nothing, exit 0"]
    fingerprint -->|different| checks
    has -->|no| quiet
    has -->|yes| checks
    checks --> ok{"all passed?"}
    ok -->|yes| clear["remove the marker<br/>store the fingerprint"]
    ok -->|no| first{"blocked before?"}
    first -->|no| block["decision: block<br/>reason lists each failure"]
    first -->|yes| warn["systemMessage only<br/>keep the marker"]
```

The default trigger is `changed`: the gate compares a fingerprint of the tree (every file's size and
modification time) with the one the last passing check stored, so a file moved by `cp` or `sed` counts
even though no write tool reported it. `marker` is the older tool-only mode and `always` runs every
stop. The fingerprint lives next to the marker at `<state dir>/<session>-<delivery id>.snapshot.json`. The
build source is always walked, whatever its folders are called, so a `content/build/` directory cannot
hide a change behind the ignore list.

A tree that cannot be packed — a symlink, a manifest entry that does not exist, a manifest that is not
UTF-8, a path that resolves outside the project, a member name that is not UTF-8, a file under
`private/` — is a failed check, not a check that did not run: it is the deliverable that is broken.
`collect()` and `write_archive()` raise `BuildError` for all of them, so nothing reaches the gate as a
bare `ValueError` traceback with the artifact's findings lost; the failure hash encodes with
`surrogateescape` and every emitted message escapes a name that is not UTF-8, so the hook's JSON stays
printable.

A corrupt artifact is the same shape: `zipfile.BadZipFile` is neither `OSError` nor `LeakGuardError`,
so the artifact scan now answers `failed` with "the artifact cannot be read" — a deliverable that
cannot be read is broken, not unavailable. And every check runs inside a backstop: an exception that
escapes it becomes a `failed` check naming the error type, so the hook always answers with JSON and a
known leak never dies on a traceback.

The marker is `<state dir>/<session>-<delivery id>.json`, where the state dir is
`PRIMER_HOOK_STATE_DIR` when set and `~/.cache/primer/state` otherwise. When that default cannot be
written, as in DSH's sandbox, it is `primer-state-<uid>` under the temp folder, unless that folder is the
current directory, the project root or inside it: the fallback never lands in the project. A block that cannot be recorded only warns,
because it would otherwise repeat without end. The session id is reduced to safe characters first. That is
what keeps one repository with several projects from gating the wrong one (INVARIANT 8).

The leak check looks at two archives: the artifact on disk, and a rebuild of the current tree into a
temporary folder. Either one leaking is a failure, so a stale zip cannot hide a file copied into the
source after the last build. `[gate] rebuild = false` drops the second half for a project whose
deliverable is assembled some other way.

When the rebuild stops — a read-only sandbox leaves no usable temp folder, or the tree cannot be
packed — the findings the artifact already showed are kept: the check is `failed`, and its detail ends
with "the leak was found in the artifact on disk" and "the rebuild did not run" plus the error, last
because warnings keep only the detail's last lines. With no findings, only an `OSError` or
`LeakGuardError` makes the check one that did not run, and INVARIANT 7's "could not run warns" covers
that half alone; a tree that cannot be packed stays `failed` and blocks with or without findings. The
block obeys the marker rule above: it lands only while the state folder is writable, so in a fully
read-only sandbox the stop warns that a check failed and was not blocked.

A check is `pytest` or `leak`. A check that cannot run (no built zip, no `private/`) warns and never
blocks; `pytest` exiting 5 means "no tests collected" and is a skip too. A check that fails blocks once per
distinct failure: the gate hashes what failed — the leak guard's `Finding` objects plus any
`BuildError` text, so a new packing problem after an already blocked leak blocks again, never an
`OSError`'s text, which can hold a random temp path; failing test names for `pytest`, never the whole
output, whose duration changes on every run — so a new finding blocks again
while the same one only warns. The finding objects are the input, not the rendered detail: a name
holding a newline is hashed whole instead of up to its first line. So an unchanged leak blocks again, and
spends one of the five blocks, only when that material changes: a `BuildError` appears, changes or is
fixed, or a rebuild that found more than a stale artifact stops or recovers. A rebuild that stops on an
`OSError` or `LeakGuardError` with an up-to-date artifact changes nothing, so the stop only warns.
The marker keeps that hash, and a session that keeps producing new
failures stops blocking after `MAX_BLOCKS_PER_SESSION` (5) so a wedged session can still end
(INVARIANT 6).

`primer hooks init` writes `.primer/hooks/` from the packaged template and writes
`.claude/settings.json` only when that file does not exist yet; an existing one is left for the owner to
merge by hand (INVARIANT 9).

## Packaging And Entry Points

The same engine ships through three surfaces, and only the first one `pip` installs:

| Surface | Carries | Runs |
|---|---|---|
| Python package (`pip install`) | the engine: policy, leak guard, build, CLI | `primer leak`, `primer build`, `primer gate` |
| Claude Code plugin (`.claude-plugin/`, `hooks/`, `commands/`, `scripts/`) | the wiring: a `PostToolUse` mark, the `Stop` gate, `/primer:leak` | `scripts/gate.py`, which calls the installed package |
| DSH bundle (`tools/dsh_hooks/`) | the same wiring inside DeepSeek Harness | `dispatch.py`, which calls `tools/claude_hooks/` |

The plugin is deliberately thin: it carries no copy of the engine. A vendored copy would drift from
`src/primer/` and double the surface that can leak. When the package is missing, `scripts/gate.py`
writes the install line to stderr and exits 0, because a missing install is not a leak and must never
block a session (INVARIANT 14).

## The Hooks On This Machine

Two registrations run the same repository checks, and neither is part of the product:

| Where | What runs | Documented in |
|---|---|---|
| Claude Code, user level | `~/.claude/settings.json` points at `tools/claude_hooks/*.py` | [`tools/README.md`](../tools/README.md) |
| DeepSeek Harness, web profile | a bundle mounts the bridge, whose `dispatch.py` calls the same scripts | [`tools/dsh_hooks/README.md`](../tools/dsh_hooks/README.md) |

They check this repository only: each script decides whether the action concerns Primer and passes
anything else through untouched.

## How Work Moves

```mermaid
stateDiagram-v2
    [*] --> Discussion
    Discussion --> NextStep: the owner decides and moves the file
    NextStep --> Implementing: the owner names the file
    Implementing --> Verifying: style and tests
    Verifying --> Implementing: a check fails
    Verifying --> Done: the owner confirms
    Done --> [*]: delete the plan file
```

The rule behind the last arrow: a plan file exists only while its work does, so a finished plan is
deleted in the same turn the owner confirms, never archived and never marked done.
