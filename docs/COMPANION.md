# Companion Packages

A companion — a separate distribution for a specific kind of repository — imports Primer and keeps its
own tables in the same policy file:

```python
from primer.policy import REQUIRED, Policy, load_policy, validate_required, validate_table
from primer.leak import LeakConfig, find_leaks, scan_members
```

The dependency is one-way: a companion pins Primer by tag, and Primer never imports a companion or knows
one exists.

The tables a companion owns are read from the merged policy, never from one file:

- `policy.data["<table>"]` is the merge of every `.primer/policy.toml` found, the nearest file winning
  key by key. Validate that table, not the copy in a single file.
- Pass `policy.files[0]` as the `source` of `validate_table`. Errors then name the nearest policy file,
  even when the offending key came from a folder above it.
- `Policy` is frozen, but its nested tables are dicts: treat `data` as read-only, fill your own
  defaults and run your own semantic checks, then return your own object. Do not edit `policy.data`.
