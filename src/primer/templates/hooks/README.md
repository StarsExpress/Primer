# Hook template (this project)

Written by `primer hooks init`. Registration belongs to each project: this folder is the template,
`.claude/settings.json` is the thing Claude Code reads.

## What It Does

Two entries, both calling the same command:

| Event | Command | What it does |
|---|---|---|
| `PostToolUse` (`Edit`, `Write`, `NotebookEdit`) | `primer gate --mark` | records that this session touched the project, in a state file outside the repo |
| `Stop` | `primer gate` | runs the policy's `[gate] checks`, once per change, and blocks the stop once if one fails |

The marker is per (session, delivery id), so a repository with several projects gates only the one
this session edited. A session that changed nothing gets no marker and costs nothing.

## Setup, Once Per Project

1. `pip install` primer, pinned to a tag (top-level README, "Install").
2. `primer hooks init` — writes this folder and, if it does not exist yet, `.claude/settings.json`.
3. **Put the pinned Python in the hook's `command`.** The template says `python3`; replace it with the
   interpreter that has `primer` installed, or the hook runs a Python that cannot find the package.
4. Commit `.claude/settings.json` (it is the registration) and `.primer/hooks/`. Do not commit the state
   directory: it lives under `~/.cache/primer/state` unless `PRIMER_HOOK_STATE_DIR` says otherwise, and
   when that default cannot be written, as in a sandbox, it is `primer-state-<uid>` under the temp folder.

## What The Gate Runs

`[gate] checks` in `.primer/policy.toml`, in order, stopping at the first failure:

- `pytest` — `python -m pytest -q` in the project folder, same interpreter as the hook
- `leak` — the leak guard on the built delivery zip against `private/`

## Exit And Decision Behavior

The command always exits 0 and prints one JSON object, because a hook that crashes lets everything through:

- a failing check → `{"decision": "block", "reason": ...}` with the tail. **Once.** The next stop is allowed
  with a warning, so a check that cannot pass can never loop. A block that cannot be recorded — the state
  folder is unwritable — only warns, and that warning repeats on every stop. With `trigger = "marker"`
  nothing can be recorded, so no check runs and nothing warns; that silence is not a pass.
- a check that could not run (no delivery zip, no `private/`) → `{"systemMessage": ...}` only; this is not a
  failure of the deliverable, but the report must say the check did not run.
- no policy above the cwd, no marker, or unreadable input → nothing at all.

## Limits

- The hook only fires for sessions whose cwd is inside this project. A session opened at a parent folder
  does not get it: that is the trade-off of each project registering itself.
- `[gate] checks` names are a fixed set; the policy validator refuses anything else. For an extra command,
  add another hook entry to `.claude/settings.json` — that file is the project's, not Primer's.
