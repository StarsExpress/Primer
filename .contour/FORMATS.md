# Worked examples

The shapes below are what `contour check` accepts under this repository's policy. They win over the
examples the `contour` skill ships, and every one of them was checked against `.contour/policy.toml`
before it was written here.

## Commit

```text
feat: state the version-control conventions.

Why: the branching, commit and pull-request rules existed only as history, so
every session inferred them and some inferred them differently.

What: `.contour/policy.toml` states the rules, `.contour/FORMATS.md` carries
the worked examples, and the `conventions` CI job judges a pull request by its
base commit's policy.

Co-authored-by: DeepSeek <noreply@deepseek.com>
```

A subject and a pull-request title carry no scope: `commits.scope` and `prs.scope` are both `forbid`, so `feat:` is right and `feat(policy):` is not.

`Why` says what problem the change solves, not what the diff does. `What` says what the commit does, at
the same level of intent: a file-by-file recount belongs in the diff. A commit body carries a fixed
vocabulary — `Why`, `What`, `Verification`, `Risk`, `Refs` — so the commit's `What` is the pull
request's `Changes`; a pull-request body takes free labels instead, which is how it can name a
`Behavior Changes` section that a commit cannot. The subject is imperative, stays within 72 characters,
and ends with a period: `[add_period]` requires one on every text, so every example here carries one.
`Verification` and `Risk` are allowed but not required, so add them when a reader needs them; when
`Verification` appears it names the command and its outcome, because `none` is an honest answer and an
invented result never is.

An agent signs what it writes: `commits.agent_coauthor`, `prs.agent_coauthor` and `merges.agent_coauthor`
are all `require`, and the address must be one of `commits.agents` — today `noreply@deepseek.com`. The
line is `Co-authored-by: DeepSeek <noreply@deepseek.com>` and it goes at the end of
the commit, the pull-request body and the landing message.

## Merge commit

```text
Merged PR #12 into main.

feat: state the version-control conventions.

Co-authored-by: DeepSeek <noreply@deepseek.com>
```

The subject follows `merges.message_subject`; GitHub's own "Merge pull request #12 from …" wording does
not, so a merge that will be checked goes through `gh pr merge --subject`. The body is the pull-request
title, which is why `merges.message_body_required` is empty: the merge button writes a title and no
sections, and requiring sections would fail `contour check --current` on `main` and `dev` after every
merge.

## Pull request

Title:

```text
feat: state the version-control conventions.
```

Body:

```text
### Why
The branching, commit and pull-request rules existed only as history.

### Changes
- Add `.contour/policy.toml` and the pull-request template.
- Judge a pull request in a `conventions` CI job.
- Pin Contour in `requirements-dev.txt`.

### Behavior Changes
- A pull request without this section fails `contour check` in CI.
- `primer` behaves as before: `src/primer/` and the wheel are unchanged.

### Verification
- `contour check --current` -> no violations.
- `blusher check . && python3 -m pytest -q` -> 136 passed.

### Risk
The adopting pull request is judged by its own copy of the policy.

Co-authored-by: DeepSeek <noreply@deepseek.com>
```

The split is presentational, in the shape the Contour skill's own examples use: `contour check
--message <file> --as pr` still reads one file — the title on line one, a blank line, then the body —
so the two blocks above are pasted as one text, and a `Title:` label written into that file would
become part of the title and fail the conventional form. A section with only the template's HTML
comment is empty, and an empty section fails.

`[add_period]` judges a bullet by its first line, so keep a bullet on one line: a wrapped bullet whose
first line carries no period fails even when its last line does.

`Changes` is the intent, at bullet level. `Behavior Changes` is the difference a reader observes after
the merge, so it names things that worked one way and now work another; write `None` when the product
behaves as before, and be precise about which product, because CI and the development tools changing is
not the same as `primer` changing.
