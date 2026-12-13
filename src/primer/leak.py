"""Leak guard: assert that nothing under `private/` reached the deliverable.

Sensitive material lives under `private/` in the repository on purpose. The only leak boundary is the shipped zip. This module reads `private/`, indexes
what must not ship, and then checks a built zip or folder against that index.

Six detectors exist; a project turns on the ones that suit its data (`leak.detectors`):

  canary     a verbatim `LEAK-CANARY:<id>` from a private file appears in a shipped file.
  file_hash  a shipped file is byte-identical to a private file.
  window     a run of `window_lines` consecutive lines of a private text file appears in a shipped
             file (a pasted block; needs `window_min_distinct` different lines so that data with many
             repeated lines, such as intent labels, does not match by chance).
  long_line  one line of at least `long_line_chars` characters of a private text file appears in a
             shipped file (a pasted answer). Lines in `shared_lines` are allowed on both sides.
  basename   a shipped file has the same name as a private file (an accidental include).
  mirror     a shipped file sits where a private file mirrors it: `private/<subdir>/X` is the deliverable
             path `<prefix>X`.

Which private files are read: every file outside `LOCAL/` (a git-ignored escape hatch) whose name is
not in `skip_private_names`. A file is scanned as text when it decodes as UTF-8, whatever its suffix,
so an unusual suffix is never silently skipped; `skip_private_suffixes` is the explicit way to leave
one out of the text detectors. The standard library only, so it runs anywhere.
"""

from __future__ import annotations

import hashlib
import os
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator

from primer.policy import Policy

CANARY_PATTERN = re.compile(r"LEAK-CANARY:[A-Za-z0-9_-]+")
LOCAL_FOLDER_NAME = "LOCAL"

KIND_PATH = "PATH LEAK"
KIND_FILE = "FILE LEAK"
KIND_CANARY = "CANARY LEAK"
KIND_CONTENT = "CONTENT LEAK"
KIND_LINE = "LINE LEAK"


class LeakGuardError(Exception):
    """The guard could not do its job (a folder or the target is missing): do not ship."""


def normalize_line(line: str) -> str:
    return " ".join(line.split()).lower()


@dataclass(frozen=True)
class LeakConfig:
    """The leak section of a policy, with the lists turned into sets that are quick to test."""

    private_dir: Path
    detectors: frozenset[str]
    window_lines: int
    window_min_distinct: int
    long_line_chars: int
    skip_private_names: frozenset[str]
    basename_exempt: frozenset[str]
    skip_private_suffixes: frozenset[str]
    shared_lines: frozenset[str]
    mirror_subdir: str
    mirror_prefix: str

    @classmethod
    def from_policy(cls, policy: Policy) -> "LeakConfig":
        leak = policy.section("leak")

        return cls(
            private_dir=policy.resolve(leak["private_dir"]),
            detectors=frozenset(leak["detectors"]),
            window_lines=leak["window_lines"],
            window_min_distinct=leak["window_min_distinct"],
            long_line_chars=leak["long_line_chars"],
            skip_private_names=frozenset(
                name.lower() for name in leak["skip_private_names"]
            ),
            basename_exempt=frozenset(name.lower() for name in leak["basename_exempt"]),
            skip_private_suffixes=frozenset(
                suffix.lower() for suffix in leak["skip_private_suffixes"]
            ),
            shared_lines=frozenset(
                normalize_line(line) for line in leak["shared_lines"]
            ),
            mirror_subdir=leak["mirror"]["private_subdir"],
            mirror_prefix=leak["mirror"]["prefix"],
        )


@dataclass
class Secrets:
    """Everything under private/ that must not ship, each item with the file it came from."""

    canaries: set[str] = field(default_factory=set)
    windows: dict[str, str] = field(default_factory=dict)
    long_lines: dict[str, str] = field(default_factory=dict)
    file_hashes: dict[str, str] = field(default_factory=dict)
    basenames: dict[str, str] = field(default_factory=dict)
    mirrored_paths: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Finding:
    kind: str
    shipped: str
    detail: str

    def format(self) -> str:
        return f"{self.kind:<12}: shipped '{self.shipped}' {self.detail}"


def window_hashes(text: str, window_lines: int, min_distinct: int) -> Iterator[str]:
    """A hash for every window of `window_lines` consecutive normalized lines with enough variety."""
    lines = [normalize_line(line) for line in text.splitlines()]

    for start in range(0, len(lines) - window_lines + 1):
        window = lines[start : start + window_lines]

        if len(set(window)) < min_distinct:
            continue

        yield hashlib.sha256("\n".join(window).encode("utf-8")).hexdigest()


def long_lines(text: str, min_characters: int) -> Iterator[str]:
    """Every normalized line long enough to be a pasted answer; comments and canary lines excluded."""
    for line in text.splitlines():
        normalized = normalize_line(line)

        if (
            len(normalized) >= min_characters
            and not normalized.startswith("#")
            and not normalized.startswith("leak-canary")
        ):
            yield normalized


def collect_secrets(config: LeakConfig) -> Secrets:
    """Index everything under private/ that must not ship."""
    secrets = Secrets()
    detectors = config.detectors
    mirror_dir = config.private_dir / config.mirror_subdir

    for path in sorted(config.private_dir.rglob("*")):
        if not path.is_file():
            continue

        relative_parts = path.relative_to(config.private_dir).parts
        lowered_name = path.name.lower()

        if (
            LOCAL_FOLDER_NAME in relative_parts
            or lowered_name in config.skip_private_names
        ):
            continue

        raw = path.read_bytes()

        if "file_hash" in detectors:
            secrets.file_hashes.setdefault(hashlib.sha256(raw).hexdigest(), str(path))

        if "mirror" in detectors and mirror_dir in path.parents:
            mirrored = config.mirror_prefix + path.relative_to(mirror_dir).as_posix()
            secrets.mirrored_paths[mirrored] = str(path)

        if "basename" in detectors and lowered_name not in config.basename_exempt:
            secrets.basenames.setdefault(path.name, str(path))

        if path.suffix.lower() in config.skip_private_suffixes:
            continue

        try:
            text = raw.decode("utf-8")

        except UnicodeDecodeError:
            continue

        if "canary" in detectors:
            secrets.canaries.update(CANARY_PATTERN.findall(text))

        if "window" in detectors:
            for window_hash in window_hashes(
                text, config.window_lines, config.window_min_distinct
            ):
                secrets.windows.setdefault(window_hash, str(path))

        if "long_line" in detectors:
            for line in long_lines(text, config.long_line_chars):
                secrets.long_lines.setdefault(line, str(path))

    return secrets


def iter_target(target: Path) -> Iterator[tuple[str, bytes]]:
    """(member name, raw bytes) for every file in a zip or a folder."""
    if target.is_file() and target.suffix == ".zip":
        with zipfile.ZipFile(target) as zip_file:
            for name in zip_file.namelist():
                if not name.endswith("/"):
                    yield name, zip_file.read(name)

    elif target.is_dir():
        for path in sorted(target.rglob("*")):
            if path.is_file():
                yield path.relative_to(target).as_posix(), path.read_bytes()

    else:
        raise LeakGuardError(f"target not found or not a zip or folder: {target}")


def find_leaks(config: LeakConfig, target: Path) -> tuple[list[Finding], Secrets]:
    """The findings (empty when clean) and the index of secrets that was checked against."""
    return scan_members(config, iter_target(target))


def scan_members(
    config: LeakConfig, members: Iterable[tuple[str, bytes]]
) -> tuple[list[Finding], Secrets]:
    """Check (name, bytes) pairs against private/. A companion uses this for files it ships or sends."""
    secrets = collect_secrets(config)
    detectors = config.detectors
    findings: list[Finding] = []

    for name, raw in members:
        if "mirror" in detectors:
            for mirrored, source in secrets.mirrored_paths.items():
                if name == mirrored or name.endswith("/" + mirrored):
                    findings.append(
                        Finding(KIND_PATH, name, f"mirrors private file {source}")
                    )

        if "basename" in detectors and os.path.basename(name) in secrets.basenames:
            source = secrets.basenames[os.path.basename(name)]
            findings.append(Finding(KIND_PATH, name, f"matches private file {source}"))

        if "file_hash" in detectors:
            file_hash = hashlib.sha256(raw).hexdigest()

            if file_hash in secrets.file_hashes:
                source = secrets.file_hashes[file_hash]
                findings.append(Finding(KIND_FILE, name, f"is identical to {source}"))

        text = raw.decode("utf-8", errors="replace")

        if "canary" in detectors:
            for token in CANARY_PATTERN.findall(text):
                if token in secrets.canaries:
                    findings.append(
                        Finding(KIND_CANARY, name, f"holds the token {token}")
                    )

        if "window" in detectors:
            for window_hash in window_hashes(
                text, config.window_lines, config.window_min_distinct
            ):
                if window_hash in secrets.windows:
                    source = secrets.windows[window_hash]
                    findings.append(
                        Finding(
                            KIND_CONTENT,
                            name,
                            f"repeats {config.window_lines} consecutive lines of {source}",
                        )
                    )
                    break  # One hit per file is enough to fail it.

        if "long_line" in detectors:
            for line in long_lines(text, config.long_line_chars):
                if line in secrets.long_lines and line not in config.shared_lines:
                    source = secrets.long_lines[line]
                    findings.append(
                        Finding(KIND_LINE, name, f"repeats a long line of {source}")
                    )
                    break  # One hit per file is enough to fail it.

    return findings, secrets


def summary_line(secrets: Secrets, private_dir: Path) -> str:
    return (
        f"secrets: {len(secrets.file_hashes)} files, {len(secrets.windows)} line windows, "
        f"{len(secrets.long_lines)} long lines, {len(secrets.canaries)} canaries, "
        f"{len(secrets.basenames)} names, {len(secrets.mirrored_paths)} mirrored paths "
        f"under {private_dir}/"
    )
