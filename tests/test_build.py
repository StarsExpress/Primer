"""`primer build`: what the archive holds, what it refuses, and that two builds are identical."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from helpers import make_project
from primer.build import BuildError, build, write_archive
from primer.cli import main
from primer.policy import load_policy

BUILD_POLICY = """[delivery]
id = "P"
zip = "P.zip"

[build]
source = "content"
publish_dir = "dist"
"""


def project(tmp_path: Path, policy_text: str = BUILD_POLICY) -> Path:
    """A project whose deliverable is built from content/."""
    root = make_project(tmp_path, policy_text)
    (root / "content").mkdir()

    return root


def write(root: Path, relative: str, text: str = "text\n") -> Path:
    """One file under the project."""
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")

    return path


def names(archive: Path) -> list[str]:
    """The members of a built zip."""
    with zipfile.ZipFile(archive) as opened:
        return sorted(opened.namelist())


def test_dir_mode_packs_the_source_and_skips_the_drop_lists(tmp_path: Path) -> None:
    root = project(tmp_path)
    write(root, "content/a.txt")
    write(root, "content/sub/b.txt")
    write(root, "content/.DS_Store")
    write(root, "content/cache.pyc")

    archive, count = build(load_policy(root))

    assert names(archive) == ["a.txt", "sub/b.txt"]
    assert count == 2


def test_always_include_adds_a_file_from_the_project_root(tmp_path: Path) -> None:
    policy = BUILD_POLICY + 'always_include = ["LICENSE"]\n'
    root = project(tmp_path, policy)
    write(root, "content/a.txt")
    write(root, "LICENSE")

    archive, _ = build(load_policy(root))

    assert names(archive) == ["LICENSE", "a.txt"]


def test_manifest_mode_packs_only_what_it_lists(tmp_path: Path) -> None:
    policy = BUILD_POLICY + 'mode = "manifest"\nmanifest = "MANIFEST.txt"\n'
    root = project(tmp_path, policy)
    write(root, "content/a.txt")
    write(root, "content/b.txt")
    write(root, "MANIFEST.txt", "a.txt\n")

    archive, _ = build(load_policy(root))

    assert names(archive) == ["a.txt"]


def test_a_manifest_entry_that_does_not_exist_is_an_error(tmp_path: Path) -> None:
    policy = BUILD_POLICY + 'mode = "manifest"\nmanifest = "MANIFEST.txt"\n'
    root = project(tmp_path, policy)
    write(root, "content/a.txt")
    write(root, "MANIFEST.txt", "a.txt\nmissing.txt\n")

    with pytest.raises(BuildError, match="missing.txt"):
        build(load_policy(root))


def test_a_manifest_that_is_not_utf8_is_a_build_error(tmp_path: Path) -> None:
    policy = BUILD_POLICY + 'mode = "manifest"\nmanifest = "MANIFEST.txt"\n'
    root = project(tmp_path, policy)
    write(root, "content/a.txt")
    (root / "MANIFEST.txt").write_bytes(b"\xff\xfe a.txt\n")

    with pytest.raises(BuildError, match="not UTF-8"):
        build(load_policy(root))


def test_a_manifest_entry_outside_the_project_is_a_build_error(tmp_path: Path) -> None:
    policy = BUILD_POLICY + 'mode = "manifest"\nmanifest = "MANIFEST.txt"\n'
    root = project(tmp_path, policy)
    write(root, "content/a.txt")
    (tmp_path / "outside.txt").write_text("outside\n", encoding="utf-8")
    write(root, "MANIFEST.txt", "../../outside.txt\n")

    with pytest.raises(BuildError, match="outside"):
        build(load_policy(root))


def test_an_always_include_outside_the_project_is_a_build_error(tmp_path: Path) -> None:
    policy = BUILD_POLICY + 'always_include = ["../outside.txt"]\n'
    root = project(tmp_path, policy)
    write(root, "content/a.txt")
    (tmp_path / "outside.txt").write_text("outside\n", encoding="utf-8")

    with pytest.raises(BuildError, match="outside"):
        build(load_policy(root))


def test_an_archive_name_that_is_not_utf8_is_a_build_error(tmp_path: Path) -> None:
    root = project(tmp_path)
    write(root, "content/a.txt")

    with pytest.raises(BuildError, match="UTF-8"):
        write_archive({"x\udcff": root / "content" / "a.txt"}, root / "P.zip")


def test_a_file_under_private_is_refused(tmp_path: Path) -> None:
    policy = BUILD_POLICY + 'always_include = ["private/answers.txt"]\n'
    root = project(tmp_path, policy)
    write(root, "content/a.txt")
    write(root, "private/answers.txt")

    with pytest.raises(BuildError, match="private"):
        build(load_policy(root))


def test_an_empty_source_is_an_error(tmp_path: Path) -> None:
    root = project(tmp_path)

    with pytest.raises(BuildError, match="nothing to pack"):
        build(load_policy(root))


def test_two_builds_of_the_same_tree_are_byte_identical(tmp_path: Path) -> None:
    root = project(tmp_path)
    write(root, "content/a.txt")
    write(root, "content/sub/b.txt")
    policy = load_policy(root)

    first, _ = build(policy)
    before = first.read_bytes()
    second, _ = build(policy)

    assert second.read_bytes() == before


def test_the_command_builds_and_reports(tmp_path: Path, capsys) -> None:
    root = project(tmp_path)
    write(root, "content/a.txt")

    assert main(["build", "--root", str(root)]) == 0
    assert "built" in capsys.readouterr().out
    assert (root / "dist" / "P.zip").is_file()


def test_the_command_returns_2_when_the_source_is_missing(tmp_path: Path, capsys) -> None:
    policy = BUILD_POLICY.replace('source = "content"', 'source = "missing"')
    root = project(tmp_path, policy)

    assert main(["build", "--root", str(root)]) == 2
    assert "build failed" in capsys.readouterr().err


def test_a_symlink_is_refused(tmp_path: Path) -> None:
    root = project(tmp_path)
    write(root, "content/a.txt")
    write(root, "private/answers.txt")
    (root / "content" / "link.txt").symlink_to(root / "private" / "answers.txt")

    with pytest.raises(BuildError, match="symlink"):
        build(load_policy(root))


def test_always_include_refuses_a_symlink(tmp_path: Path) -> None:
    policy = BUILD_POLICY + 'always_include = ["license.txt"]\n'
    root = project(tmp_path, policy)
    write(root, "content/a.txt")
    write(root, "private/answers.txt")
    (root / "license.txt").symlink_to(root / "private" / "answers.txt")

    with pytest.raises(BuildError, match="symlink"):
        build(load_policy(root))
