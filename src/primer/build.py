"""Pack the deliverable: what `primer build` does.

`[build]` in the policy says where the material comes from and which names never travel. The archive is
`[build] publish_dir / [delivery] zip`, the same file `primer leak` checks by default.

Two modes:

  dir       every file under `source`, minus the drop lists
  manifest  only the paths listed in `manifest`, written relative to `source`

`always_include` adds repository-relative files a walk or a manifest would miss, such as a licence.
Anything under `[leak] private_dir` is refused even when a manifest names it: the build must never be
the step that leaks. Two builds of the same tree are byte-identical, because paths are sorted and the
timestamp is fixed, so a rebuilt artifact cannot hide a change from review.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from primer.policy import Policy

ARCHIVE_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
FILE_MODE = 0o644


class BuildError(Exception):
    """The archive could not be built; nothing was written."""


def _private_directory(policy: Policy) -> Path:
    """The folder that must never enter an archive."""
    return policy.resolve(policy.section("leak")["private_dir"]).resolve()


def _under(path: Path, folder: Path) -> bool:
    """Whether the path is the folder itself or sits inside it."""
    return path == folder or folder in path.parents


def _is_dropped(path: Path, names: set[str], suffixes: set[str]) -> bool:
    """Whether the drop lists exclude this file."""
    return path.name.lower() in names or path.suffix.lower() in suffixes


def _arcname(path: Path, source: Path, root: Path) -> str:
    """The name the file gets inside the archive: relative to the source, else to the project root."""
    resolved = path.resolve()
    base = source if _under(resolved, source.resolve()) else root

    try:
        return resolved.relative_to(base.resolve()).as_posix()

    except ValueError:
        raise BuildError(
            f"{path} is outside {root}; the archive holds files under the project only"
        ) from None


def _manifest_paths(policy: Policy, source: Path) -> list[Path]:
    """The files a manifest names, relative to the source; a missing entry is an error, never a skip."""
    manifest = policy.resolve(policy.section("build")["manifest"])

    if not manifest.is_file():
        raise BuildError(f"build.manifest does not exist: {manifest}")

    try:
        contents = manifest.read_text(encoding="utf-8")

    except UnicodeDecodeError:
        raise BuildError(f"build.manifest is not UTF-8: {manifest}") from None

    paths: list[Path] = []

    for line in contents.splitlines():
        text = line.strip()

        if not text or text.startswith("#"):
            continue

        path = source / text

        if not path.is_file():
            raise BuildError(f"{manifest}: '{text}' is not a file under {source}")

        paths.append(path)

    return paths


def _candidate_paths(policy: Policy, source: Path) -> list[Path]:
    """Every file the mode offers, before the drop lists and the private check."""
    if policy.section("build")["mode"] == "manifest":
        return _manifest_paths(policy, source)

    return sorted(path for path in source.rglob("*") if path.is_file())


def collect(policy: Policy) -> dict[str, Path]:
    """The archive's members: archive name to the file on disk. Raises BuildError when it cannot build."""
    table = policy.section("build")
    source = policy.resolve(table["source"])

    if not source.is_dir():
        raise BuildError(f"build.source is not a folder: {source}")

    private = _private_directory(policy)
    names = {name.lower() for name in table["drop_names"]}
    suffixes = {suffix.lower() for suffix in table["drop_suffixes"]}
    members: dict[str, Path] = {}

    for path in _candidate_paths(policy, source):
        resolved = path.resolve()

        if path.is_symlink():
            raise BuildError(f"{path} is a symlink; the deliverable holds regular files only")

        if _under(resolved, private):
            raise BuildError(f"{path} is under {private}; the deliverable never contains it")

        if _is_dropped(path, names, suffixes):
            continue

        members[_arcname(path, source, policy.root)] = path

    for relative in table["always_include"]:
        path = policy.resolve(relative)

        if not path.is_file():
            raise BuildError(f"build.always_include names a missing file: {relative}")

        if path.is_symlink():
            raise BuildError(f"{relative} is a symlink; the deliverable holds regular files only")

        path = path.resolve()

        if _under(path, private):
            raise BuildError(f"{relative} is under {private}; the deliverable never contains it")

        members[_arcname(path, source, policy.root)] = path

    if not members:
        raise BuildError(f"nothing to pack under {source}")

    return members


def _printable(name: str) -> str:
    """A name for an error message: one that is not UTF-8 cannot be printed, so its bytes are escaped."""
    return name.encode("utf-8", "backslashreplace").decode("utf-8")


def write_archive(members: dict[str, Path], destination: Path) -> None:
    """Write the members into the zip at `destination`, sorted and timestamped for reproducibility."""
    for name in members:
        try:
            name.encode("utf-8")

        except UnicodeEncodeError:
            raise BuildError(
                f"an archive name must be UTF-8: {_printable(name)}"
            ) from None

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")

    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(members):
            info = zipfile.ZipInfo(name, date_time=ARCHIVE_TIMESTAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = FILE_MODE << 16
            archive.writestr(info, members[name].read_bytes())

    temporary.replace(destination)


def build(policy: Policy) -> tuple[Path, int]:
    """Build the archive the policy names; returns it and how many files it holds."""
    members = collect(policy)
    destination = policy.delivery_zip()
    write_archive(members, destination)

    return destination, len(members)
