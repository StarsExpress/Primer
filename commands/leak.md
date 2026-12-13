---
description: Check the built deliverable for private material that leaked into it
---
Run the leak guard from the project root and report what it says:

```bash
python3 -m primer leak $ARGUMENTS
```

Exit code 0 is clean, 1 is a finding, and 2 is "the guard could not run". A 2 is not a clean result:
say what was missing (policy, `private/`, or the built artifact) and stop. For a 1, list each finding
and fix the artifact; do not add anything to a skip list without asking the owner.
