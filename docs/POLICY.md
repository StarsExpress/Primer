# Policy Reference

The values that change from project to project live in `.primer/policy.toml`; the rules that do not
change live in the code. Every key has a default, shown below.

## Build

| Key | Default | What it means |
|---|---|---|
| `[build] source` | `content` | The folder the archive is packed from |
| `[build] mode` | `dir` | `dir` walks the source; `manifest` packs only the paths the manifest lists |
| `[build] manifest` | `""` | The list file for `manifest` mode, written relative to the source |
| `[build] always_include` | `[]` | Project-relative files added whether or not the walk or manifest names them, such as a license |
| `[build] drop_names` | `[".DS_Store", "__pycache__", ".pytest_cache", ".ruff_cache"]` | Names never packed |
| `[build] drop_suffixes` | `[".pyc", ".pyo"]` | Suffixes never packed |
| `[build] publish_dir` | `dist` | Where the archive is written |

## Leak

| Key | Default | What it means |
|---|---|---|
| `[leak] detectors` | `["canary", "file_hash", "window", "long_line"]` | Which comparisons are awake; `basename` and `mirror` are the other two |
| `[leak] skip_private_names` | `["readme.md", ".gitkeep", ".ds_store"]` | Private files that may exist without being indexed; compared in lower case |
| `[leak] skip_private_suffixes` | `[]` | Suffixes kept out of the text detectors |
| `[leak] basename_exempt` | `[]` | Private names a shipped file may reuse |
| `[leak] shared_lines` | `[]` | Lines allowed on both sides, such as a license header |
| `[leak] mirror` | `gold` → `data/` | Declares that `private/gold/X` is the artifact's `data/X` |

## Example

A project that packs `content/`, guards its private material, allows a shared import line, and receives
`report.pdf` under the same name as a private draft:

```toml
[delivery]
id = "release"            # Gate marker is filed under this.
zip = "release.zip"       # Artifact the outside receives.
leak_invariant = "Nothing from private/ may appear in the artifact"   # Printed, not enforced.

[build]
source = "content"        # The folder the archive is packed from.
publish_dir = "dist"      # Where that artifact is built.

[leak]
detectors = ["canary", "file_hash", "window", "long_line", "basename", "mirror"]
private_dir = "private"
skip_private_names = ["readme.md", ".gitkeep", ".ds_store"]
basename_exempt = ["report.pdf"]
shared_lines = ["import numpy as np"]
mirror = { private_subdir = "gold", prefix = "data/" }
```

## Notes

- **Primer can build the artifact, and it can check one you built.** `primer build` packs `[build] source`
  into `dist/<zip>` and refuses anything under `private/`; `primer leak` does not care which step wrote
  the zip, so a build script of your own works exactly as well.
- There is no glob filter over the repository. What may enter the archive is decided by the source
  folder, the two drop lists and `always_include`; what may be inside it is decided by the detectors.
- `primer leak` with no arguments reads `[build] publish_dir` / `[delivery] zip`; name a folder with
  `--target` when the artifact is not a zip.
- When `[delivery] leak_invariant` is set, the report opens with it, so a failure names the rule it was
  checking as well as the finding.
