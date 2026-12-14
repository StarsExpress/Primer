# Decisions

> **Load when:** something looks wrong or unused and you are about to "fix" it, or you are about to choose an approach the runbook does not already fix.

The single source of truth for what was decided, what looks odd but is intentional, and what was
rejected. Before changing anything here, read the row that explains it; a row is a reason, not a
preference.

## 1. Looks Wrong, But Is Intentional

| Item | Why |
|---|---|
| `primer gate` exits 0 even when it blocks | Claude Code reads the decision from the JSON on stdout; a non-zero exit means the hook itself failed, which is a different thing. The block lives in `{"decision": "block"}`. |
| After one block, the next Stop only warns | A gate that cannot pass must not force a turn forever. The marker keeps `blocked_at` so the second Stop can tell it already blocked once. |
| The marker lives in `~/.cache/primer/state`, not in the repository | It is per machine and per session, must never be committed, and `PRIMER_HOOK_STATE_DIR` exists so tests keep it in `tmp_path`. |
| There is no style baseline | Blusher has none, and the one this repository kept was empty by policy: a violation is fixed in the code, never accepted. Deleting the file changed no accepted violation. |
| The DSH dispatcher counts a Stop block from the JSON decision, not from exit code 2 | The gate always exits 0 and puts the block in its JSON, so counting exit codes would never fire. A block is a block only when the gate said so; a warning keeps the counter high instead of resetting it, or block and warn would alternate forever. |
| `post_write` records a path only when the file exists | The bridge fires `PostToolUse` even after a `PreToolUse` denial, and a denied write leaves no file. Recording it would make the Stop gate run for a change that never happened. |
| The snapshot scan skips the state folder even when it sits inside the repository | A test, or a user who set `PRIMER_HOOK_STATE_DIR`, can put state under the repo; state is never a change to the repository. |
| `tests/` keeps four appearance rules off through `[[tool.blusher.overrides]]` | A test takes pytest's fixture names, has no signature to hint, and reads better as grouped steps. The override names `type-hints`, `abbreviation`, `constants-above-functions` and `statement-wall`; the other rules still apply to tests. |
| This repository has no `.primer/policy.toml` and no `private/` | Primer ships a policy engine and a leak guard; this checkout has nothing to guard. So the repository's own Stop gate runs the appearance check and `pytest`, and `primer gate` here would correctly say nothing. |
| `hooks` and `git_hooks` have no consumer | They reserve the names for hook wiring not built yet (a session-start or pre-tool-use hook, a pre-commit hook). Nothing in Primer or a companion reads them today; removing them would change no current behavior, so it is a schema decision for a later release, not a cleanup. |
| `sandbox` and `canvas` are reserved for a companion, not for Primer | A companion that imports Primer reads this same policy file and owns those tables; Primer never reads them and never names the companion. Removing them as "unused" would break that companion's schema. |
| `tomli` is a dependency only below Python 3.11 | `tomllib` is in the standard library from 3.11. The 3.10 CI leg is what proves the fallback still installs. |
| The default `[gate] checks` are `leak` and `pytest` | The old default listed the three appearance checks and no leak check, so a project that followed the README had none of the product's protection. The default is now the two checks that can actually catch a bad deliverable. |
| The gate triggers on a fingerprint of the tree, not on the marker alone | The marker is written only by tools that report writes, so `cp private/x content/` from a shell bypassed the gate entirely. The fingerprint (size and modification time of every file) catches that; `trigger = "marker"` keeps the old behaviour for anyone who wants it. |
| The leak check scans the artifact and a rebuild of the tree | One archive is what will ship, the other is what the tree would produce. Checking only the artifact let a planted file pass until someone rebuilt; checking only the rebuild would miss a stale zip that still holds a leak. Both are scanned, and either one failing blocks. |
| A tree that cannot be packed is a failed check, not "did not run" | A symlink into `private/`, a missing manifest entry or an empty source is not an unavailable engine: it is a deliverable that cannot be built. Reporting it as "did not run" let a symlink into `private/` pass with a warning, which is the exact fail-open shape this release removes. |
| The failure hash is built from stable material, never the whole output | The first version hashed the full pytest output, which contains `1 failed in 0.12s`; two runs of unchanged code produced two hashes, so every stop blocked again. The hash now uses the failing test ids for `pytest` and the findings for the leak guard. |
| A session blocks at most five times, then warns | A stable hash makes a loop unlikely, but a session that keeps producing genuinely new failures could still burn tokens. The cap is the backstop; the message says so. |
| An unwritable state folder is named in the block | If the marker cannot be written, the gate cannot remember that it blocked, so it would block every stop and never say why. The reason now names the path and `PRIMER_HOOK_STATE_DIR`. |
| `always_include` checks the symlink before resolving the path | `Path.resolve()` follows the link, so `is_symlink()` was always false there. It is checked on the unresolved path now. |
| The block is per distinct failure, not per session | "Blocks once, then warns" let a second, newly added leak pass with a warning after the first one was blocked. The gate now hashes the failing checks and their findings: a different set blocks again, the same set only warns. |
| The fingerprint never skips folders inside `[build] source` | The ignore list is by name, so `content/build/x.md` was invisible to the change detector while `primer build` packed it. The build source is walked in full; the list still applies to the rest of the project. |
| `pytest` exiting 5 is a skip, not a failure | Exit 5 means no tests were collected. Blocking a project for having no tests was noise, not protection. |
| A missing Python package is reported in a `systemMessage`, not on stderr at exit 0 | A stderr line from a hook that exits 0 is easy to miss, and a virtual environment makes the wrong `python3` likely. The message names the interpreter and the install line, and no check is claimed to have run. |
| `leak_invariant` is printed, never enforced | It names the rule for whoever reads a failure; enforcing it would mean parsing prose. The detectors are the rules, and the line is a label that makes a failed run self-explaining. |
| `primer build` packs the artifact instead of leaving every project to write its own script | The `[build]` keys were accepted and read by nothing, which is a schema that lies. A default path also lowers the onboarding cost: `primer build` then `primer leak` is two commands, and a project with its own build script still works, because the guard only needs a zip or a folder. |
| The archive is deterministic: sorted members, a fixed 1980 timestamp | A rebuild that changes only metadata must not look like a new artifact, and a grader comparing two builds must see the content change, not the clock. |
| The build refuses anything under `private/`, even when a manifest or `always_include` names it | The guard can only check what was built; refusing at the source is defence in depth, so the step that assembles the deliverable is never the step that leaks. |
| `gate.leak_check` is `auto` by default, `always` blocks when there is no artifact, `never` skips | A project with no build yet should not be blocked by a check that had nothing to look at, but a project that says `always` means it. |
| The Claude Code plugin is a thin wrapper, not a second copy of the engine | A vendored copy would drift from `src/primer/` and double the surface that can leak. The plugin carries the hooks and a slash command; `scripts/gate.py` calls the installed package, and when it is missing it says so instead of failing silently. |
| The policy folder is `.primer/` | The product is Primer, so its files say so. The earlier folder name is not read: a project still carrying it simply has no policy, which `primer leak` reports as exit 2 and the gate treats as a project without one. |

## 2. Rejected

| Approach | Why it was rejected |
|---|---|
| A sandbox test runner for slow browser tests | There is nothing slow to hide: the whole suite runs in about two seconds, with no browser, no network and no third-party service. A runner would add an API key, a pinned SDK and a template to maintain in exchange for nothing measurable. |
| A `pre_bash` hook | It exists where the owner forbids the model to run git, a deploy CLI or the database client. Primer has no such rule, so a Bash hook would have nothing to enforce. |
| A `session_start` hook that reprints rules | It exists to restore a document after a compaction. Here `CLAUDE.md` is short and points at this folder, so there is nothing large to restore; the hook would only add noise. |
| Putting the style engine in `src/primer/style.py` | The owner scoped the product to the policy engine and the leak guard. The appearance checks belong to Blusher, a separate plugin, so Primer ships no style rule and no `["style"]` check. |
| A DataFrame-naming rule in the checker | Primer never imports pandas, so the rule could never fire. |
| The 3.10–3.14 matrix on every push | For a two-second suite the information is worth less than the minutes; the matrix runs on a pull request, the quick leg runs on push. |
| Copying sandbox and shard scripts for completeness | Dead code with a maintenance cost is worse than an absent feature; the reason for each absence is recorded above instead. |

## 3. Decided

| Decision | Why |
|---|---|
| CI: `quick` on push to main, `full` matrix plus `package` on a pull request, one aggregate `ci` check | A merge should be checked on every supported Python and against the wheel it will ship, while a push to main stays fast. The aggregate job gives branch protection one stable name whatever the matrix size. |
| A `test` extra in `pyproject.toml` | CI installs with `-e ".[test]"`, which also proves the packaging metadata resolves; without it the workflow needs a `||` fallback. |
| The test-document rule is enforced by a test, not by prose | `tests/test_runbook_docs.py` fails on a missing document, an orphan document, an unlinked document, a dead link, a document without its third-line trigger, or a plan file without its three-line shape. |
| Two-phase folders with a mechanical shape | `discussions/` then `next_steps/`, one file per item, title plus blank plus one-line summary, so `head -n 3` answers "what is next" without opening anything. |
| The policy vocabulary reserves a `runbook` table | A companion package may want to describe this folder. It is unrelated to the folder itself and Primer never reads it. |
| `format`, `style` and `names` leave Primer at 0.4.0, check names and reserved tables both | They belong to Blusher, a separate plugin that imports nothing from Primer. Keeping them reserved promised engines Primer would never ship and left two tables no companion reads; a policy that still names them is refused with the same error as any other unknown check. |
| Primer's own checkout uses Blusher as its only appearance checker | `requirements-dev.txt` pins it by tag; CI runs it in an `appearance` job, the Stop gate runs it with a probe so a missing install warns instead of blocking, and the write hooks call its file and content modes. Nothing under `src/primer/` imports it and the wheel does not carry it. `tests/` keeps four rules off through a path override instead of being excluded. |
| `tools/check_code_style.py` and its baseline are deleted | Blusher 0.2 covers the same rules plus line length and naming, checks one file and in-memory content for the write hooks, and scopes rule ignores by path so tests keep the rest. The checker's own tests go with it; the rules are now versioned in Blusher and pinned by tag. The wheel is unchanged, so the product version does not move. |
