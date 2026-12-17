# CLAUDE.md

Guidance for agent sessions in this repository. Keep it short: the detail lives in `runbook/`.

## What This Is

Primer is a plugin for a repository that hands some of its directories to people who cannot see the
rest: a policy engine, a leak guard, and a gate that says so when a change is made. The shipped product
is `src/primer/`; `tools/` is development tooling and never ships.

## Read This First

`runbook/INVARIANTS.md`, in full, before any task. It holds the working rules and the rules that must
stay true. Read it again after every compaction: a summary of an earlier conversation is not a
substitute, and a rule recalled from memory may be incomplete.

Then `runbook/README.md` routes you to the file for the task at hand.

## Working On Something

Work moves in one direction: discuss it in `runbook/discussions/`, the owner decides and moves the file
into `runbook/next_steps/`, then implement only that file. Never act on a `discussions/` file. When the
owner confirms the work is done, delete the plan file in the same turn.

## Commands

`runbook/COMMANDS.md`.

## Done Means

`blusher check . && python3 -m pytest -q`, over the whole repository. The repository's own Stop hooks
run both, `requirements-dev.txt` pins Blusher, and a missing Blusher is reported rather than blocking. A
new test script without its page in `runbook/tests/` fails `pytest`.

Version control is decided in `.contour/policy.toml` and judged by `contour` in CI; the local gate does
not duplicate that check.
