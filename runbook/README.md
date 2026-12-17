# Primer runbook

> **Load when:** you are starting any task in this repository; this file says which other file to read.

Task-scoped knowledge, read on demand, in the style the agent skills use: each file opens with a
one-line description of when it is worth loading, holds one topic, and is short enough to read in
full.

The name is the operations one: a runbook is the written procedure someone — or something — follows
for a given situation. Here the reader is usually an agent, and the situation is the task in front of
it. Nothing here restates the code; where a file and the code disagree, the code wins and the file
is wrong.

`CLAUDE.md` at the repository root is the entry point. It sends you to `INVARIANTS.md` first, then
back here to pick the file for your task.

## Read This First, By Task

| If you are about to... | Read |
|---|---|
| Start any task, or check what "done" means | [INVARIANTS.md](INVARIANTS.md), "Working Rules" |
| Change a rule that must never break | [INVARIANTS.md](INVARIANTS.md), the table below the rules |
| Understand how the pieces fit before editing `src/primer/` | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Add or change a test, or decide which test file to extend | [tests/INDEX.md](tests/INDEX.md), then the matching `TEST_*.md` |
| Install, test, check appearance, pack or install the hooks | [COMMANDS.md](COMMANDS.md) |
| Ask "why is this like that?" before changing it | [DECISIONS.md](DECISIONS.md) |
| Before your first commit, or before opening a pull request | `.contour/policy.toml` for the rules, `.contour/FORMATS.md` for worked examples |
| Do the next piece of decided work | one file in `next_steps/`, the one the owner names |
| (never act on these) | `discussions/`: one file per open topic, context only |

## The Two Phases

Work moves in one direction, and a plan file exists only while its work does:

```text
discussions/<TOPIC>.md   →   next_steps/<TOPIC>.md   →   code + tests + runbook   →   delete the plan
     talk it through            the owner names it          the change lands              the owner confirms
```

- **Discuss first.** A `discussions/` file is one open topic: what is being weighed, what the options
  cost, what Claude leans toward and why. Nothing there is decided, so **never act on it**. No task
  starts from a discussion.
- **Decide, then move the file.** When the owner decides, the same file moves into `next_steps/` with
  `mv`, keeping its name; the decision it records is now the work order.
- **Execute only what is named.** Work on the file in `next_steps/` the owner names, and nothing else.
  A session that finds two plausible plan files asks; it does not pick.
- **Delete after the owner confirms.** When the owner says the work is done (the gate passed, the
  report was accepted), delete the plan file in that same turn. Do not archive it, do not mark it
  done, do not leave a summary behind: a plan that survives its work is a lie about what is next.
- **Keep the plan current.** If a decision replaces earlier text in a plan file, rewrite or delete
  that text in place. Revision notes stacked on top of old text are how a plan file stops being true.
- One file per item, no numbering, no implied order, priority changes at any time.

Every file in both folders opens the same way, so the whole folder can be skimmed without opening
anything:

```text
line 1: # Title
line 2: (blank)
line 3: one-line summary: what it is and where it stands
```

`tests/test_runbook_docs.py` fails CI when a file in either folder breaks that shape.

## Finding A File Without Opening Everything

```bash
head -n 3 runbook/next_steps/*.md        # title and status of each decided item
head -n 3 runbook/discussions/*.md       # same for open topics (context only; never act)
grep -H "Load when" runbook/*.md         # when each top-level file is worth reading
grep -H "Add tests here when" runbook/tests/*.md   # where a new test belongs
```

## What Is In This Folder

| File | What it holds |
|---|---|
| `README.md` | this map, and the two-phase rule |
| `INVARIANTS.md` | working rules every task follows, then the rules that must stay true and what enforces each |
| `ARCHITECTURE.md` | the shape of the system and its diagrams: modules, policy resolution, the leak guard, the gate |
| `DECISIONS.md` | what was decided and why, including what looks wrong and is intentional |
| `COMMANDS.md` | every command worth running, with the reason it is the one to run |
| `tests/INDEX.md` | which test file a change belongs to |
| `discussions/`, `next_steps/` | the two phases, one file per item |

## Keeping This Folder Healthy

- **A new test script ships with its document and its `INDEX.md` row, in the same change.** CI fails
  otherwise (`tests/test_runbook_docs.py`), and so does the Stop gate, which runs `pytest`.
- **A new must-not-break rule** gets a row in `INVARIANTS.md` and a sentence saying what enforces it.
  A rule with no enforcement is marked "none, by design" with the reason, not left blank.
- **A decision** goes into `DECISIONS.md` with its reason; how it works goes into `ARCHITECTURE.md`.
- **A behavior change** updates the paragraph of `ARCHITECTURE.md` that describes it, in the same
  change. A diagram that disagrees with the text is fixed with the text.
- **`CLAUDE.md` stays short.** Anything needed for only one kind of task belongs here instead.
