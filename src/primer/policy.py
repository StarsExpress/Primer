"""Read and validate `.primer/policy.toml`, the one place where a project says how it differs.

The engine never guesses. A policy is looked for in the folder you start from and in every folder
above it; the nearest file wins key by key and the farther ones act as defaults (so a parent folder
may hold defaults shared by the projects below it). Anything wrong stops the run:

  - no policy anywhere        -> PolicyNotFound (a guard that cannot find its policy must not pass);
  - a key the engine does not know, or a value of the wrong type -> PolicyError (a typo must not
    silently switch a check off);
  - a required key missing    -> PolicyError.

This package validates only the tables it acts on:

  validated : delivery, build, leak, gate
  reserved  : runbook, hooks, git_hooks, sandbox, canvas
  unknown   : anything else -> PolicyError, still fail closed

The reserved tables belong to whatever companion package needs them. They are carried through
untouched, so a companion can validate them against its own schema with `validate_table`, and a
policy file stays the one place that says everything about a project. This package knows the five
reserved *names* and nothing about their contents.
"""

from __future__ import annotations

import copy
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib

else:
    import tomli as tomllib

from primer import __version__

POLICY_RELATIVE_PATH = Path(".primer") / "policy.toml"

LEAK_DETECTORS = ("canary", "file_hash", "window", "long_line", "basename", "mirror")
BUILD_MODES = ("dir", "manifest")
LEAK_CHECK_MODES = ("auto", "always", "never")
GATE_TRIGGERS = ("changed", "marker", "always")
# What `[gate] checks` may name; anything else is a typo and stops the run.
GATE_CHECKS = ("pytest", "leak")
# Tables this package does not validate and must not interpret. Their names are the whole of what a
# companion package adds to the shared vocabulary; a typo in one of them is still an error.
RESERVED_SECTIONS = (
    "runbook",
    "hooks",
    "git_hooks",
    "sandbox",
    "canvas",
)

# `REQUIRED` marks a key with no default: it must be written in some policy file. Public alongside
# `validate_table` so a companion schema can use the same rule.
REQUIRED = object()

# Every key this package knows, with its default. A dict default is a nested table. A key whose
# default is `REQUIRED` has no default and must be written in a policy file.
SCHEMA: dict[str, Any] = {
    "delivery": {
        "id": REQUIRED,
        "zip": REQUIRED,
        "leak_invariant": "",
        "engine": "",
    },
    "build": {
        "mode": "dir",
        "source": "content",
        "manifest": "",
        "always_include": [],
        "drop_names": [".DS_Store", "__pycache__", ".pytest_cache", ".ruff_cache"],
        "drop_suffixes": [".pyc", ".pyo"],
        "publish_dir": "dist",
    },
    "leak": {
        "private_dir": "private",
        "detectors": ["canary", "file_hash", "window", "long_line"],
        "window_lines": 8,
        "window_min_distinct": 4,
        "long_line_chars": 80,
        "skip_private_names": ["readme.md", ".gitkeep", ".ds_store"],
        "basename_exempt": [],
        "skip_private_suffixes": [],
        "shared_lines": [],
        "mirror": {"private_subdir": "gold", "prefix": "data/"},
        "forbidden_terms": {"patterns": []},
    },
    "gate": {
        "checks": ["leak", "pytest"],
        "leak_check": "auto",
        "trigger": "changed",
        "rebuild": True,
        "timeout_seconds": 540,
    },
}


class PolicyError(Exception):
    """The policy is missing, unreadable or wrong: the caller must stop, not carry on."""


class PolicyNotFound(PolicyError):
    """No `.primer/policy.toml` in the start folder or any folder above it."""


@dataclass(frozen=True)
class Policy:
    """A validated policy: `root` is the folder that holds the nearest `.primer/policy.toml`.

    `data` is the merged tables: every file from the start folder upwards supplied only the keys the
    nearer ones left out. `files` lists those files nearest first, so `files[0]` is the nearest one and
    the file a companion should name in its errors.

    The dataclass is frozen, but the nested tables are plain dicts: a companion must treat `data` as
    read-only and return its own object instead of editing this one.
    """

    root: Path
    data: dict[str, Any]
    files: tuple[Path, ...]

    def section(self, name: str) -> dict[str, Any]:
        """One table of the policy. A reserved table is present only when a file wrote it."""
        return self.data[name]

    def resolve(self, relative: str) -> Path:
        """A path from the policy, relative to the project folder."""
        return self.root / relative

    def delivery_zip(self) -> Path:
        """The built zip that the outside receives: `[build] publish_dir` / `[delivery] zip`."""
        return self.resolve(self.data["build"]["publish_dir"]) / self.data["delivery"]["zip"]


def find_policy_files(start: Path) -> list[Path]:
    """Every `.primer/policy.toml` from `start` upwards, nearest first."""
    found = []

    for folder in [start.resolve(), *start.resolve().parents]:
        candidate = folder / POLICY_RELATIVE_PATH

        if candidate.is_file():
            found.append(candidate)

    return found


def _defaults(schema: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}

    for key, default in schema.items():
        if isinstance(default, dict):
            result[key] = _defaults(default)

        elif default is REQUIRED:
            result[key] = None

        else:
            result[key] = copy.deepcopy(default)

    return result


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)

    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)

        else:
            merged[key] = copy.deepcopy(value)

    return merged


def validate_table(
    data: dict[str, Any], schema: dict[str, Any], where: str, source: Path
) -> None:
    """Reject unknown keys and values of the wrong type in one table.

    Public so a companion package can check the reserved tables it owns against its own schema, with
    the same messages and the same fail-closed rules as this package. Validate the merged table
    (`policy.data["sandbox"]`), not one file's copy: the key may have come from a farther file, and the
    merged result is what the project means. Pass `policy.files[0]`, the nearest policy file, as
    `source`: the message then names that file, not the one that wrote the key.

        validate_table(policy.data["sandbox"], MY_SCHEMA["sandbox"], "sandbox", policy.files[0])

    A companion then fills its own defaults and applies the checks only it understands (a URL must be
    https, a value must be one of two words), returning a new object; it must not edit `policy.data`.
    """
    for key, value in data.items():
        dotted = f"{where}.{key}" if where else key

        if key not in schema:
            known = ", ".join(sorted(schema))
            raise PolicyError(f"{source}: unknown key '{dotted}' (known here: {known})")

        default = schema[key]

        if isinstance(default, dict):
            if not isinstance(value, dict):
                raise PolicyError(f"{source}: '{dotted}' must be a table")

            validate_table(value, default, dotted, source)

        elif not _has_type(value, default):
            raise PolicyError(f"{source}: '{dotted}' must be {_type_name(default)}")


def validate_required(
    data: dict[str, Any], schema: dict[str, Any], where: str
) -> None:
    """Reject a key marked `REQUIRED` that no policy file wrote. Public for companion schemas."""
    for key, default in schema.items():
        dotted = f"{where}.{key}" if where else key

        if isinstance(default, dict):
            validate_required(data[key], default, dotted)

        elif default is REQUIRED and not data[key]:
            raise PolicyError(
                f"required key '{dotted}' is missing from every policy file"
            )


def _has_type(value: Any, default: Any) -> bool:
    if default is REQUIRED or isinstance(default, str):
        return isinstance(value, str)

    if isinstance(default, bool):
        return isinstance(value, bool)

    if isinstance(default, int):
        return isinstance(value, int) and not isinstance(value, bool)

    if isinstance(default, list):
        return isinstance(value, list) and all(isinstance(item, str) for item in value)

    return False


def _type_name(default: Any) -> str:
    if default is REQUIRED or isinstance(default, str):
        return "a string"

    if isinstance(default, bool):
        return "true or false"

    if isinstance(default, int):
        return "an integer"

    return "a list of strings"


def _validated_part(parsed: dict[str, Any], source: Path) -> dict[str, Any]:
    """The tables this package validates; reserved tables are checked for shape and left alone."""
    known: dict[str, Any] = {}

    for key, value in parsed.items():
        if key in SCHEMA:
            known[key] = value

            continue

        if key in RESERVED_SECTIONS:
            if not isinstance(value, dict):
                raise PolicyError(f"{source}: '{key}' must be a table")

            continue

        names = ", ".join(sorted([*SCHEMA, *RESERVED_SECTIONS]))
        raise PolicyError(f"{source}: unknown key '{key}' (known here: {names})")

    return known


def _check_meaning(data: dict[str, Any]) -> None:
    """The checks that need more than a type: allowed names, ranges, the engine version."""
    leak = data["leak"]
    unknown = [name for name in leak["detectors"] if name not in LEAK_DETECTORS]

    if unknown:
        raise PolicyError(
            f"leak.detectors has unknown detector(s) {unknown}; allowed: {list(LEAK_DETECTORS)}"
        )

    if leak["window_lines"] < 1 or leak["long_line_chars"] < 1:
        raise PolicyError(
            "leak.window_lines and leak.long_line_chars must be at least 1"
        )

    if not 1 <= leak["window_min_distinct"] <= leak["window_lines"]:
        raise PolicyError(
            "leak.window_min_distinct must be between 1 and leak.window_lines"
        )

    if leak["forbidden_terms"]["patterns"]:
        raise PolicyError(
            "leak.forbidden_terms.patterns is reserved and not implemented yet; "
            "a pattern list that is silently ignored would look like protection, so it is refused"
        )

    if data["build"]["mode"] not in BUILD_MODES:
        raise PolicyError(f"build.mode must be one of {list(BUILD_MODES)}")

    if data["gate"]["leak_check"] not in LEAK_CHECK_MODES:
        raise PolicyError(f"gate.leak_check must be one of {list(LEAK_CHECK_MODES)}")

    if data["gate"]["trigger"] not in GATE_TRIGGERS:
        raise PolicyError(f"gate.trigger must be one of {list(GATE_TRIGGERS)}")

    for name in data["gate"]["checks"]:
        if name not in GATE_CHECKS:
            raise PolicyError(
                f"gate.checks entry '{name}' must be one of {list(GATE_CHECKS)}"
            )

    _check_engine_version(data["delivery"]["engine"])


def _version_tuple(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def _check_engine_version(requirement: str) -> None:
    """Only the form `>=X.Y[.Z]` is understood; anything else is refused, not ignored."""
    if not requirement:
        return

    match = re.fullmatch(r">=\s*(\d+(?:\.\d+)*)", requirement.strip())

    if not match:
        raise PolicyError(
            f"delivery.engine must look like '>=0.1', not '{requirement}'"
        )

    if _version_tuple(__version__) < _version_tuple(match.group(1)):
        raise PolicyError(
            f"delivery.engine needs primer {requirement}; installed is {__version__}. "
            "Update the pinned tag in requirements-dev.txt."
        )


def load_policy(start: Path | None = None) -> Policy:
    """The merged, validated policy for the folder `start` (default: the current folder)."""
    start_folder = Path(start) if start is not None else Path.cwd()
    files = find_policy_files(start_folder)

    if not files:
        raise PolicyNotFound(
            f"no {POLICY_RELATIVE_PATH.as_posix()} in {start_folder.resolve()} or any folder above it"
        )

    merged = _defaults(SCHEMA)

    for policy_file in reversed(files):
        try:
            with policy_file.open("rb") as handle:
                parsed = tomllib.load(handle)

        except (OSError, tomllib.TOMLDecodeError) as error:
            raise PolicyError(f"{policy_file}: cannot read policy: {error}") from error

        validate_table(_validated_part(parsed, policy_file), SCHEMA, "", policy_file)
        merged = _deep_merge(merged, parsed)

    validate_required(merged, SCHEMA, "")
    _check_meaning(merged)

    return Policy(root=files[0].parent.parent, data=merged, files=tuple(files))
