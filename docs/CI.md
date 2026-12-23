# CI And Pre-Commit

The guard does not need the Stop hook. Anything that can run a command can run it — point it at the
artifact, never at the repository, because the repository contains `private/` and every private file
would match itself.

GitHub Actions, after the build step:

```yaml
- run: pip install "primer @ git+https://github.com/StarsExpress/Primer@v0.6.0"
- run: primer leak
```

Pre-commit, on the deliverable folder:

```yaml
# .pre-commit-config.yaml
repos:
  - repo: local
    hooks:
      - id: primer-leak
        name: primer leak
        entry: python3 -m primer leak --target content
        language: system
        pass_filenames: false
        always_run: true
```
