"""Rebuild the example archive with a private file inside it, so the demo has something to catch."""

from __future__ import annotations

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
PRIVATE_ANSWER = ROOT / "private" / "answers.txt"
TARGET = ROOT / "dist" / "minimal.zip"


def main() -> int:
    """Zip content/ and add the private answer as answers.txt."""
    TARGET.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(TARGET, "w") as archive:
        for path in sorted(CONTENT.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(CONTENT).as_posix())

        archive.write(PRIVATE_ANSWER, "answers.txt")

    print(f"planted private/answers.txt in {TARGET.relative_to(ROOT)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
