# test_gate.py

> **Add tests here when:** changing the marker, what a Stop runs, the JSON decision and its wording, the `hooks init` template writer, or the rule that a check which cannot run warns instead of blocking.

- **Kind:** pure Python. The tests call `mark`, `run_gate` and `scaffold_hooks` with a payload directly,
  keep the state folder in `tmp_path` through `PRIMER_HOOK_STATE_DIR`, and run `pytest` as a subprocess
  only where the check itself is what is under test.
- **Covers:** a marker is one file per (session, delivery id); a hostile session id cannot escape the
  state folder; marking without a policy says nothing; no policy and no marker are silent; a session that
  never edited the project is silent; a change made through Bash is noticed without a marker; the first stop checks even without a marker and the next one with nothing new is silent; `trigger = "marker"` keeps the old silence and `"always"` runs every stop; a planted leak is caught even when the artifact on disk is stale; a symlink into `private/` is a failed check rather than an unavailable one; a new finding blocks again while the same one only warns; a rebuild that stops keeps the artifact's findings blocking for both an `OSError` and a `LeakGuardError`, with both closing sentences on the detail's last lines, while a clean artifact with either error only warns; a manifest the gate cannot read, whether it is not UTF-8 or names a path outside the project, is a failed check that keeps the findings rather than a traceback; a name that is not UTF-8 is hashed and printed as an escaped one instead of crashing the hook; the failure hash ignores a pytest duration and an `OSError`'s temp path, covers a `BuildError`'s whole text, past a newline in a path, so a new packing problem blocks again with or without findings; an unchanged leak on an up-to-date artifact only warns when the rebuild stops on an `OSError` or `LeakGuardError` and again when it recovers; a different failing test or a different finding is a different failure; a session stops blocking after the cap, also when the marker cannot be written there; an unwritable default state folder falls back to the temp folder, unless that fallback is a link, belongs to another user, or the temp folder is the current directory, the project root or inside it; with no writable state folder a failure warns and does not block, on the first stop and again on the second; the warning names the refused temp fallback only when it was the folder tried and refused, never with an override set or no temp folder at all; the fingerprint keeps `[build] source` even when it holds a folder called `build`; `pytest` exiting 5 is a skip rather than a failure; a broken policy is loud rather than silent; a failing check blocks
  once and the next Stop only warns; a passing run clears the marker and says nothing; a check that could
  not run warns and does not block; an unknown check name is a policy error; unreadable stdin is an empty payload; the command line prints one
  JSON object and nothing else, including when it blocks; `hooks init` writes the template and a settings
  file, never overwrites an existing settings file, and keeps an edited template file unless `--force`.
- **Not here:** the leak check's own behavior ([TEST_LEAK.md](TEST_LEAK.md)), the policy schema
  ([TEST_POLICY.md](TEST_POLICY.md)), or this repository's own hooks in `tools/` ([TEST_CLAUDE_HOOKS.md](TEST_CLAUDE_HOOKS.md)).
- **Known gaps:** a real Claude Code or DSH session is not driven here; the tests speak the hook protocol
  directly. The `timeout_seconds` path (a check that outlives its budget) needs a sleeping subprocess and
  is not exercised.
