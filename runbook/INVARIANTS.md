# Invariants

> **Load when:** you are starting a task (read "Working Rules"), or a change might touch a rule that must never break (read the table).

The rules below are acceptance checks, not background reading: if a change could affect one, verify it
before reporting done. "Coverage" names what enforces it today; "none, by design" says why no test
exists, so that row has to be checked by hand.

## Working Rules

Every task follows these, in this order.

- **Order of work**: explore (read-only) → discuss in `runbook/discussions/` → the owner decides and
  moves that file to `next_steps/` → implement → verify → report. A task whose premise contradicts the
  code or this runbook stops and reports; it is never redesigned on the way.
- **What to work on**: only the file in `next_steps/` that the owner names. Never act on anything in
  `discussions/`; nothing there is decided.
- **Done means the gate passes**, over the whole repository and never a single test file:
  `python -m tools.check_code_style` and `python -m pytest -q`, the whole suite in about two seconds. The repository's
  Stop hooks run both (`tools/claude_hooks/stop_gate.py`); CI runs them on every push and adds the
  3.10–3.14 matrix plus the wheel build on a pull request.
- **The product boundary is `src/primer/`**. `tools/` never ships: `setuptools` finds packages under
  `src/` only. `format`, `style` and `names` stay accepted-but-skipped gate checks until an engine
  ships with the product; do not move the house style checker into `src/primer/`.
- **Tests**: add the test where `runbook/tests/INDEX.md` points. A new test script ships with its
  `runbook/tests/<STEM>.md` and its row in that table, in the same change; CI fails otherwise
  (`tests/test_runbook_docs.py`).
- **Code style**: the rules are `python -m tools.check_code_style`. `tools/code_style_baseline.json`
  stays `{}`: a violation is fixed in the code, never accepted into the baseline.
- **Fail closed**: a check that could not run is reported as "did not run", never as clean; a policy
  problem stops the run instead of falling back to defaults.
- **Say what you could not verify**: a real Claude Code session, a DSH session after a profile change,
  a Windows path, a macOS-only detail.
- **This machine's configuration is not code**: do not change `~/.claude/settings.json` or the DSH
  profile unless the owner asks for that specific change.
- **Record decisions** in `DECISIONS.md` with the reason; how the thing works goes to
  `ARCHITECTURE.md`. Never record either in `CLAUDE.md`.
- **Serve the next agent**: a behavior change updates `ARCHITECTURE.md` and the matching `TEST_*.md`
  in the same change, and removes the `next_steps/` file once the owner confirms the work is done.

## The Rules That Must Stay True

| # | Invariant | Detail | Coverage |
|---|---|---|---|
| 1 | The nearest `.primer/policy.toml` wins key by key, and every file farther up supplies only the defaults it alone writes. | `ARCHITECTURE.md`, "Policy Resolution" | `tests/test_policy.py::test_nearest_policy_wins_key_by_key_and_farther_ones_are_defaults`, `::test_a_policy_is_found_from_a_folder_below_it` |
| 2 | A policy problem is an error, never a silent default: an unknown key, an unknown table, a wrong type, a missing required key and broken TOML all stop the run. | `ARCHITECTURE.md`, "Policy Resolution" | `tests/test_policy.py` (one test per case), `tests/test_leak.py::test_exit_code_2_when_the_policy_is_wrong` |
| 3 | The seven reserved tables (`names`, `style`, `runbook`, `hooks`, `git_hooks`, `sandbox`, `canvas`) are carried through untouched and never interpreted here; a reserved name must still be a table. | `ARCHITECTURE.md`, "The policy file" | `tests/test_policy.py::test_a_reserved_table_is_carried_through_untouched`, `::test_a_reserved_table_is_not_validated_here`, `::test_a_reserved_name_must_still_be_a_table` |
| 4 | The detector configuration is authoritative: a detector switched off finds nothing, a window needs its distinct lines, a shared line is allowed on both sides, and `LOCAL/` is never scanned. | `ARCHITECTURE.md`, "The Leak Guard" | `tests/test_leak.py::test_a_detector_that_is_switched_off_finds_nothing`, `::test_data_with_few_distinct_lines_is_never_indexed`, `::test_a_shared_line_may_appear_on_both_sides`, `::test_the_local_folder_is_never_scanned` |
| 5 | The leak guard's exit codes are 0 clean, 1 a leak was found, 2 it could not run, and 2 means "do not ship" exactly as 1 does. | `ARCHITECTURE.md`, "The Leak Guard" | `tests/test_leak.py::test_exit_code_0_when_clean_and_1_when_a_leak_is_found`, `::test_exit_code_2_when_there_is_no_policy`, `::test_exit_code_2_when_private_is_missing`, `::test_exit_code_2_when_the_target_is_missing` |
| 6 | The Stop gate blocks once per distinct failure and only warns while the failure is unchanged, with a five-block cap per session, so a new finding blocks again but a gate that cannot pass cannot loop. | `ARCHITECTURE.md`, "The Gate" | `tests/test_gate.py::test_a_failing_check_blocks_once_then_only_warns` |
| 7 | A check that could not run warns and never blocks, and an engine this build does not have is named as skipped instead of being faked. | `ARCHITECTURE.md`, "The Gate" | `tests/test_gate.py::test_a_check_that_could_not_run_warns_and_does_not_block`, `::test_checks_this_build_cannot_run_are_named_not_faked` |
| 8 | The marker is per (session, delivery id), so a repository with several projects gates only the one the session edited, and a session that changed nothing runs nothing. | `ARCHITECTURE.md`, "The Gate" | `tests/test_gate.py::test_mark_writes_one_marker_per_session_and_delivery`, `::test_a_session_that_never_edited_the_project_is_silent` |
| 9 | `primer hooks init` never overwrites an existing `.claude/settings.json`, and keeps an edited template file unless `--force` is given. | `ARCHITECTURE.md`, "The Gate" | `tests/test_gate.py::test_hooks_init_never_overwrites_an_existing_settings_file`, `::test_hooks_init_keeps_edited_template_files_without_force` |
| 10 | The companion dependency is one-way: a companion imports Primer; Primer never imports a companion and does not know one exists. | `README.md`, "Companion packages" | none, by design: an absent import cannot be tested, and adding one would be caught in review |
| 11 | `tools/` is never in the wheel, and the wheel carries `primer/templates/hooks/*`. | `.github/workflows/ci.yml`, the `package` job | CI `package` job: `python -m zipfile -l` must list both template files |
| 12 | New code adds no style violation, and the baseline never grows. | `tools/check_code_style.py`, `tools/code_style_baseline.json` | `tests/test_code_style.py::test_primer_itself_passes_its_own_baseline`, `::test_a_baseline_entry_that_no_longer_applies_is_reported` |
| 13 | Every test script has a document in `runbook/tests/`, every document has a script, and both directions are linked from `INDEX.md`. | `runbook/tests/INDEX.md` | `tests/test_runbook_docs.py` |
| 16 | The Stop gate notices a change made outside the write tools, and the leak check scans both the artifact and a rebuild of the tree. | `ARCHITECTURE.md`, "The Gate" | `tests/test_gate.py::test_a_change_made_through_bash_is_noticed`, `::test_a_planted_leak_is_caught_even_when_the_artifact_is_stale` |
| 15 | `primer build` packs only what the mode and the drop lists allow, refuses anything under `private/`, and two builds of the same tree are byte-identical. | `ARCHITECTURE.md`, "The Build" | `tests/test_build.py` |
| 14 | The plugin manifest, the marketplace entry and `primer.__version__` agree, and every hook points at a file that exists. | `ARCHITECTURE.md`, "Packaging And Entry Points" | `tests/test_plugin_packaging.py` |
