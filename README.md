<p align="center">
  <picture>
    <source srcset="assets/logo.svg" type="image/svg+xml">
    <img src="assets/logo.png" alt="Primer: a gold and maroon shield holding a pump bottle with a keyhole." width="200">
  </picture>
</p>

# Primer: Files Leak Guard Plugin

[![DeepSeek Harness plugin](https://img.shields.io/badge/DeepSeek%20Harness-plugin-5364F0?logo=deepseek&logoColor=white&labelColor=1F2328)](https://github.com/StarsExpress/Primer#install)
[![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-D97757?logo=claude&logoColor=white&labelColor=1F2328)](https://github.com/StarsExpress/Primer#install)

[![CI](https://github.com/StarsExpress/Primer/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/StarsExpress/Primer/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-3776AB)](https://www.python.org)
[![Version](https://img.shields.io/badge/version-0.6.1-blue)](https://github.com/StarsExpress/Primer/releases)

<!-- The version badge moves with primer/__init__.py's __version__. -->

Imagine:

- **At work:** a customer receives only some subdirectories of a private repository, and an agent
  polishing their integration guide pastes internal pricing notes into what gets sent.

- **At school:** an agent updates a student-facing handout while the staff-only original sits in
  `private/` right beside it, and copying a paragraph or a grading key is all it takes to ship private info.

☝️Primer checks the change before the agent finishes its turn, against the content already known to be
private, and refuses to let the copy leave.

Like makeup primer, it goes on before anything leaves: the outside sees only intended surface, and a
flaw is refused rather than covered.

Primer is the rules for that one boundary:

1. **Fail closed:** no policy, an unknown key, a wrong type, a missing `private/` or a missing target is
   an error, never a pass. A check that could not run says so; it is never reported as clean.

2. **Engine is shared. Values belong to project:** rules live in the code. Values that change — which
   detectors, which thresholds, which files — live in each project's `.primer/policy.toml`.

3. **Pin what guards you:** a project pins a tagged version, so the last line of defense never changes unannounced.

> [!NOTE]
> Why not two repositories?
>
> The private side and public side are one piece of logic: what the private side holds constrains what
> the public side may contain, and only a checkout holding both can answer "did this leak?". **Splitting them
> turns that answer into a manual sync with no test behind it.**

## Not A Secret Scanner

Primer and a secret scanner answer different questions, and neither replaces the other.

| | A secret scanner | Primer |
|---|---|---|
| What it looks for | Strings shaped like a secret: a key, a token, a password | Content already known to be private, indexed from `private/` |
| What it catches | A secret it has never seen before | A grading key, a handout, a rubric, because it was under `private/` |
| What it cannot | Recognize a grading key; it has no secret-shaped pattern | Catch a secret that was never placed under `private/` |

They are complementary and can run together: the scanner guards the unknown, Primer guards the known.

## Install

The plugin is the hook; the package is the policy engine and the leak guard. Install both.

**As Claude Code plugin**:

```
/plugin marketplace add StarsExpress/Primer
/plugin install primer@primer
```

**As DeepSeek Harness plugin** — the same hook through the bundle in `dsh/`, without
cloning. Pin a tag (easy to read) or a commit (cannot move):

```bash
dsh plugin --profile web add "git+https://github.com/StarsExpress/Primer.git#v0.6.1&path:/dsh"
dsh plugin --profile web add "git+https://github.com/StarsExpress/Primer.git#<full-40-character-sha>&path:/dsh"
```

`git` must be on `PATH`; no clone and no `cd` is needed, and nothing is written into the repository you
are working in.

**As Python package** — the checks both plugins call, pinned to the same tag:

```bash
pip install "primer @ git+https://github.com/StarsExpress/Primer@v0.6.1"
```

Python 3.10 or newer, standard library only. Without the package the hook exits 0 instead of blocking,
because a missing installation isn't a leak; the DSH bridge only logs that message, so see
[`dsh/README.md`](dsh/README.md). Primer is not on PyPI; the tagged form is the one to keep in a project,
and the versionless form follows `main`, so it is for a first look only.

## See It In 10 Seconds

A private answer sits in `private/`, `primer build` packs `content/`, and the guard checks the zip. No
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

## How To Run

```bash
primer build                            # Pack dist/<zip> from [build] source.
primer leak                             # Check the delivery zip named in the policy.
primer leak --target dist/delivery.zip  # Check any zip or folder.
primer hooks init                       # Write .primer/hooks/ and, if absent, .claude/settings.json.
primer gate                             # The Stop hook's decision (see below).
```

| Exit code | Meaning |
|---|---|
| `0` | Clean |
| `1` | A finding matched: something in the artifact looks like private material |
| `2` | The guard never looked: no policy, a broken policy, no `private/`, no target |

Codes `1` and `2` both mean **do not ship**.

Six detectors; a project turns on what suits its data.

| Detector | It fires when |
|---|---|
| `canary` | A verbatim `LEAK-CANARY:<id>` from a private file appears in a shipped file |
| `file_hash` | A shipped file is byte-identical to a private file |
| `window` | A run of consecutive private lines appears in a shipped file (a pasted block) |
| `long_line` | One long private line appears in a shipped file (a pasted answer) |
| `basename` | A shipped file has the same name as a private file |
| `mirror` | A shipped file sits where a private file says it mirrors: `private/gold/X` as `data/X` |

The full key tables and a worked policy live in [`docs/POLICY.md`](docs/POLICY.md).

## What Each Directory May Hold

| Path | May it ship? | How Primer knows |
|---|---|---|
| `private/` | never | Every file under it is indexed; the detectors compare the artifact against that index |
| `private/LOCAL/` | never, and it is not even indexed | A git-ignored scratch folder, for material you do not want hashed or printed |
| `content/` (`[build] source`) | yes, through `primer build` | The folder the archive is packed from |
| `dist/<zip>` | yes | The artifact `primer build` writes and `primer leak` checks |
| `.primer/policy.toml` | no | It is the rules themselves, and it stays in the private repository |

## Not Covered

Primer compares an artifact with what is under `private/`. A clean run means "no copied private material
in this artifact", not "nothing private can be in it". It does **not** catch:

- **Rewritten or translated text**, or a paragraph reflowed into different line breaks.
- **Images**, scans, or a chart with the answer drawn on it.
- **Refactored code** — renamed variables, an extracted function.
- **Unicode variants** — full-width vs half-width, composed vs decomposed accents.
- **Encoded data** — base64, gzip, a compressed archive inside the artifact.
- **Small excerpts** shorter than the thresholds.
- **Anything never under `private/`** — a secret in an environment variable or the agent's context.
- **Git history** — the guard checks the artifact, not the repository.

## Stop Gate

`primer gate` reads the agent's hook JSON on stdin and **always exits 0** with one JSON object as its
decision. `PostToolUse` marks the session as having touched the project; `Stop` runs the checks when the
trigger says something changed. The key table and the fingerprint/rebuild detail live in
[`docs/GATE.md`](docs/GATE.md).

> [!WARNING]
> The plugin calls `python3` from `PATH`, which in a virtual environment is usually not the interpreter
> that has `primer`. Edit `hooks/hooks.json` to point at that interpreter. Without it the hook reports
> which Python it ran in a `systemMessage` — loudly, but no leak check happens.

CI, pre-commit and companion packages live in [`docs/`](docs/) for when you are wiring the guard in.

## License

[MIT.](LICENSE)
