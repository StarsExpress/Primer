# The leak guard drops its findings when the rebuild cannot run

> **Summary:** A rebuild that cannot run must not throw away the artifact's findings; `e16438f` and `2855f6d` do that, and the review of `2855f6d` left four things to fix in the same pull request (#24).

## Where

`_leak` in `src/primer/gate.py`. The on-disk artifact is checked first and its findings go into
`findings`; the rebuild then runs in `tempfile.TemporaryDirectory()`. Before `e16438f`, an `OSError`
there (no usable temp folder) returned `unavailable` and the findings were lost.

## Why It Matters

A leak the on-disk artifact already shows must not turn into a check that "did not run". INVARIANT 7 ("a
check that could not run warns and never blocks") does not cover it, because part of the check did run
and found something.

## Decided (2026-12-27)

When the on-disk artifact has findings and the rebuild then fails, the check is `failed`, and the message
says both things: "the leak was found" and "the rebuild did not run", with the rebuild's error.

## Implementation Notes

- With no findings, a rebuild stopped by `OSError` or `LeakGuardError` is `unavailable` and only warns.
  A tree that cannot be packed (`BuildError`) stays `failed` and blocks, with or without an artifact.
- With findings, all three say both sentences, last in the detail, because warnings keep only its last
  lines.
- The failure hash covers the set of findings and a `BuildError`'s text, so a new packing problem after
  an already blocked leak blocks again. An `OSError`'s text stays out: it can hold a random temporary
  path and would make every stop look like a new failure.

## The Limit (Decided 2026-12-27)

The behavior of a block that cannot be recorded does not change: the gate blocks only when it can write
its marker. This fix therefore makes the leak block only while a state folder is writable; in a fully
read-only sandbox the stop warns that a check failed and was not blocked. Say so wherever the fix is
described. Blocking without a marker could repeat without end under the DSH bridge.

## Left To Do After `2855f6d`

- **Test `LeakGuardError` from the rebuild.** `refuse_the_rebuild` only raises `OSError`. Cover both paths,
  with findings and with a clean artifact, and keep the sentence in `TEST_GATE.md`.
- **Say "detail" in `docs/GATE.md`.** It says the reason ends with both facts, but `_failed_reason` appends
  more text after the check's detail.
- **Hash findings from the objects, not from the detail's text.** `LEAK_FINDING_PATTERN` stops at a newline,
  so two findings whose shipped names differ after one can hash the same and the new one only warns. Drop
  the regex, keep a `BuildError`'s text in the hash and an `OSError`'s text out, and add a test with a
  newline in a shipped name.
- **State that the same leak can block again.** When the rebuild fails or recovers, the hashed material
  changes, so an unchanged leak can block again and use one of the five blocks. Say so in `docs/GATE.md`,
  `ARCHITECTURE.md` and `DECISIONS.md`, and limit the statements there that the same finding only warns.
  The behavior does not change.
