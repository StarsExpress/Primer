# Stop Gate Reference

`primer gate` is registered by the project in `.claude/settings.json`, reads Claude Code's hook JSON on
stdin, and **always exits 0** with a single JSON object as its decision. `PostToolUse` → `primer gate
--mark` records that this session touched the project; `Stop` → `primer gate` runs the checks when the
trigger says something changed.

| Key | Default | What it means |
|---|---|---|
| `[gate] checks` | `["leak", "pytest"]` | What a stop runs, in order, stopping at the first failure |
| `[gate] trigger` | `changed` | `changed` compares a fingerprint of the tree with the last pass; `marker` only notices the write tools; `always` runs every stop |
| `[gate] rebuild` | `true` | Also check a rebuild of the current tree, so a stale zip cannot hide a planted file |
| `[gate] leak_check` | `auto` | `auto` warns when there is nothing to check, `always` blocks, `never` skips |
| `[gate] timeout_seconds` | `540` | How long one check may run |

The fingerprint is every file's size and modification time, so a file moved by `cp`, `sed` or a script
counts as a change even though no write tool reported it. `[build] source` is always included, whatever
its folders are called, so `content/build/x.md` is not mistaken for a build output. The leak check then
looks at two archives: the artifact on disk, and a rebuild of the current tree in a temporary folder.
Either one leaking blocks the stop, which is what closes the stale-zip gap between "I built it" and "I
edited the source".

If the rebuild stops — a read-only sandbox leaves no usable temp folder, or the tree cannot be packed —
while the artifact on disk already shows a leak, the stop still blocks: the check's detail ends with
both facts, that the leak was found and that the rebuild did not run, and the block's reason adds its
own fix line after that detail. With no findings, only an `OSError` or `LeakGuardError` in the rebuild
is a check that did not run, which warns instead of blocking; a tree that cannot be packed stays a
failure. And this obeys the marker rule: a block needs a writable state folder, so in a fully read-only
sandbox the stop warns that a check failed and was not blocked.

A failing check blocks the stop **once per distinct failure**: it hashes what failed — the leak guard's
finding objects, never the detail's text, plus any `BuildError` text, so a new packing problem after an
already blocked leak blocks again while an `OSError` naming a random temp path cannot make the same leak
look new — and the failing test names for `pytest`, so a duration in the output cannot make the same
failure look new. A new finding blocks again while the same one only warns, and a session that keeps
producing new failures stops blocking after five blocks. An unchanged leak can still block again, and use
one of the five blocks, when what is hashed changes: a `BuildError` appears, changes or is fixed, or a
rebuild that found more than a stale artifact stops or recovers. An `OSError` or `LeakGuardError` alone
does not: with an up-to-date artifact the stop only warns. A block that cannot be recorded, because the
state folder is unwritable, only warns instead, and that warning repeats on every stop. The exception is `trigger = "marker"`: no
marker can be saved, so no check runs and nothing warns, and that silence is not a pass. A check that could
not run — no built zip, no `private/` — warns too: that is not a failure of the deliverable, but the
report must say the check did not run. `pytest` exiting 5 means "no tests collected", which is a skip
rather than a failure.
