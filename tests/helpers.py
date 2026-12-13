"""Small builders shared by the tests."""

from __future__ import annotations

import zipfile
from pathlib import Path

MINIMAL_POLICY = '[delivery]\nid = "T"\nzip = "T.zip"\n'


def write_policy(folder: Path, text: str = MINIMAL_POLICY) -> Path:
    policy_path = folder / ".primer" / "policy.toml"
    policy_path.parent.mkdir(parents=True, exist_ok=True)
    policy_path.write_text(text, encoding="utf-8")

    return policy_path


def leak_policy(leak_body: str = "", detectors: str | None = None) -> str:
    """A policy for a project `T`; `leak_body` is extra text for the [leak] table."""
    detector_line = f"detectors = {detectors}\n" if detectors is not None else ""

    return MINIMAL_POLICY + "\n[leak]\n" + detector_line + leak_body


def make_project(tmp_path: Path, policy_text: str = MINIMAL_POLICY) -> Path:
    """A project folder with a policy, an empty private/ and an empty deliverable/ next to it."""
    root = tmp_path / "A_T"
    (root / "private").mkdir(parents=True)
    (root / "deliverable").mkdir()
    write_policy(root, policy_text)

    return root


def secret_lines(tag: str, count: int, width: int = 90) -> list[str]:
    """`count` different lines, each at least `width` characters long."""
    return [
        f"{tag} secret answer {number:04d} " + "abcdefghij" * (width // 10)
        for number in range(count)
    ]


def write_lines(path: Path, lines: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return path


def zip_folder(folder: Path, zip_path: Path) -> Path:
    with zipfile.ZipFile(zip_path, "w") as zip_file:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                zip_file.write(path, path.relative_to(folder).as_posix())

    return zip_path
