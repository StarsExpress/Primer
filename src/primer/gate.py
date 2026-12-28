"""`primer gate`: the command a project's own Stop hook calls.

Registration belongs to the project (`<project>/.claude/settings.json`); this module is what that
file runs. Design and rationale: docs/GATE.md. Two entry points, both fed Claude Code's
hook JSON on stdin:

    primer gate --mark    PostToolUse: remember that this session touched the project
    primer gate           Stop: run the policy's `[gate]` checks when that marker exists

Fail **closed** on a failing check (block once, then warn), fail **open and loudly** when a check could
not run, and fail **open and loudly** when the block cannot be recorded: the marker would otherwise never
exist, so the same block would repeat without end. A hook with no policy above the cwd, no marker, or
unreadable input says nothing and exits 0: it is registered for every session in the project and must not
interfere with the others.

The marker is per (session, project id) — decision D4 — so a repository with several projects gates
only the one this session edited, and a docs-only session costs nothing (no marker, no run).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path
from typing import Any, Callable

from primer.build import BuildError, collect, write_archive
from primer.leak import (
    Finding,
    LeakConfig,
    LeakGuardError,
    find_leaks,
)
from primer.policy import Policy, PolicyError, PolicyNotFound, load_policy
from primer.text import printable

PREFIX = "[primer gate]"
HOOKS_PREFIX = "[primer hooks]"
STATE_DIR_VARIABLE = "PRIMER_HOOK_STATE_DIR"
DEFAULT_STATE_DIR = Path.home() / ".cache" / "primer" / "state"
TAIL_LINES = 40
MARKED_PATHS = 200
MAX_BLOCKS_PER_SESSION = 5
PYTEST_FAILURE_PATTERN = re.compile(r"^(?:FAILED|ERROR) (\S+)", re.MULTILINE)
TIMING_PATTERN = re.compile(r" in \d+\.\d+s")
PACK_ERROR = "the tree cannot be packed"
# A filename cannot hold a NUL, so findings whose fields are joined with one cannot collapse into
# another finding's line in the hash.
HASH_SEPARATOR = "\x00"
FINGERPRINT_SKIP = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "build",
    "node_modules",
    "venv",
}
HOOK_FILES = ("README.md", "settings.snippet.json")


@dataclass(frozen=True)
class Check:
    """One entry of the policy's `[gate] checks` after it ran (or did not)."""

    name: str
    status: str  # ok | failed | skipped | unavailable.
    detail: str = ""
    findings: tuple[Finding, ...] = ()  # The leak guard's objects, so the hash never parses `detail`.
    pack_error: str = ""  # A `BuildError`'s whole text, for the hash; a path in it may hold a newline.


# ---- payload, policy and state -------------------------------------------------------------------


def payload_from_stdin() -> dict[str, Any]:
    """Claude Code's hook JSON, or an empty dict when there is none (a hook must never crash on stdin)."""
    try:
        raw = sys.stdin.read()

    except (OSError, ValueError):
        return {}

    if not raw.strip():
        return {}

    try:
        value = json.loads(raw)

    except ValueError:
        return {}

    return value if isinstance(value, dict) else {}


def _folder(payload: dict[str, Any], root: Path | None) -> Path:
    if root is not None:
        return Path(root)

    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd:
        return Path(cwd)

    return Path.cwd()


def _session(payload: dict[str, Any]) -> str:
    return str(payload.get("session_id") or "unknown")


def state_directory(project: Path | None = None) -> Path:
    override = os.environ.get(STATE_DIR_VARIABLE, "").strip()

    if override:
        return Path(override).expanduser()

    if _writable(DEFAULT_STATE_DIR):
        return DEFAULT_STATE_DIR

    return _temporary_state_directory(project) or DEFAULT_STATE_DIR


def _writable(folder: Path) -> bool:
    """Whether a file can be created there: a sandbox refuses the write, whatever the mode bits say."""
    try:
        folder.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryFile(dir=folder):
            return True

    except OSError:
        return False


def _fallback_path() -> Path | None:
    """The fallback's name under the temp folder, or None when there is no temp folder at all, as in a
    fully read-only sandbox. Fixed, because `--mark` and every Stop are separate processes that have to
    resolve the same folder."""
    try:
        base = Path(tempfile.gettempdir())

    except OSError:
        return None

    user = os.getuid() if hasattr(os, "getuid") else None

    return base / f"primer-state-{user or 0}"


def _temporary_state_directory(project: Path | None) -> Path | None:
    """The fallback under the temp folder, or None when it cannot be written, is not this user's, or
    would land in the project: the temp folder is the current directory, the project or inside it."""
    folder = _fallback_path()

    if folder is None:
        return None

    user = os.getuid() if hasattr(os, "getuid") else None

    try:
        resolved = folder.parent.resolve()

        if resolved == Path.cwd().resolve():
            return None

        if project is not None and resolved.is_relative_to(project.resolve()):
            return None

        folder.mkdir(mode=0o700, parents=True, exist_ok=True)

        if folder.is_symlink() or (user is not None and folder.lstat().st_uid != user):
            return None

    except OSError:
        return None

    return folder if _writable(folder) else None


def _slug(value: object) -> str:
    cleaned = "".join(
        character if character.isalnum() or character in "-_" else "-"
        for character in str(value or "unknown")
    )
    return cleaned.strip("-")[:64] or "unknown"


def marker_path(policy: Policy, session: str) -> Path:
    """`<state dir>/<session>-<delivery id>.json`: one marker per (session, delivery)."""
    delivery = policy.section("delivery")["id"]

    return state_directory(policy.root) / f"{_slug(session)}-{_slug(delivery)}.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _tail(text: str) -> str:
    lines = (text or "").strip().splitlines()

    return "\n".join(lines[-TAIL_LINES:]) if lines else ""


def _read_marker(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))

    except (OSError, ValueError):
        return None

    return data if isinstance(data, dict) else None


def _write_marker(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    temporary.replace(path)


def _remove_marker(path: Path) -> None:
    try:
        path.unlink()

    except OSError:
        pass


def snapshot_path(policy: Policy, session: str) -> Path:
    """`<state dir>/<session>-<delivery id>.snapshot.json`: the tree the last check saw."""
    return marker_path(policy, session).with_suffix(".snapshot.json")


def _fingerprint(root: Path, keep: Path | None = None) -> dict[str, list[int]]:
    """Every file under the project as (size, mtime); `keep` is never skipped, whatever it is called."""
    entries: dict[str, list[int]] = {}

    for directory, directories, names in os.walk(root):
        inside_keep = keep is not None and (
            Path(directory) == keep or keep in Path(directory).parents
        )
        directories[:] = [
            name
            for name in directories
            if inside_keep or name not in FINGERPRINT_SKIP
        ]

        for name in names:
            path = Path(directory) / name

            try:
                stat = path.stat()

            except OSError:
                continue

            entries[path.relative_to(root).as_posix()] = [
                stat.st_size,
                stat.st_mtime_ns,
            ]

    return entries


def _read_snapshot(path: Path) -> dict[str, list[int]] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))

    except (OSError, ValueError):
        return None

    return data if isinstance(data, dict) else None


def _write_snapshot(path: Path, entries: dict[str, list[int]]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(json.dumps(entries, sort_keys=True), encoding="utf-8")
        temporary.replace(path)

    except OSError:
        pass


def _load(folder: Path) -> tuple[Policy | None, str]:
    """The policy for `folder`, or (None, reason). A missing policy is normal; a broken one is not."""
    try:
        return load_policy(folder), ""

    except PolicyNotFound:
        return None, ""

    except PolicyError as error:
        return None, str(error)


# ---- PostToolUse: the marker ---------------------------------------------------------------------


def mark(payload: dict[str, Any], root: Path | None = None) -> int:
    """Record that this session changed the project. Always exit 0: it must not block an edit."""
    policy, _ = _load(_folder(payload, root))

    if policy is None:
        return 0

    path = marker_path(policy, _session(payload))
    data = _read_marker(path) or {
        "session": _session(payload),
        "delivery": policy.section("delivery")["id"],
    }
    data["marked_at"] = _now()
    data["paths"] = _edited_paths(payload, policy.root, data.get("paths") or [])

    try:
        _write_marker(path, data)

    except OSError:
        return 0

    return 0


def _edited_paths(
    payload: dict[str, Any], root: Path, existing: list[str]
) -> list[str]:
    tool_input = payload.get("tool_input") or {}
    paths = [str(item) for item in existing]

    for key in ("file_path", "notebook_path", "path"):
        raw = tool_input.get(key)

        if not isinstance(raw, str) or not raw:
            continue

        try:
            value = str(Path(raw).resolve().relative_to(Path(root).resolve()))

        except (OSError, ValueError):
            value = raw

        if value not in paths:
            paths.append(value)

    return paths[:MARKED_PATHS]


# ---- Stop: run the checks ------------------------------------------------------------------------


def run_gate(
    payload: dict[str, Any],
    root: Path | None = None,
    emit: Callable[[dict[str, Any]], None] = lambda data: print(
        json.dumps(data, ensure_ascii=False)
    ),
) -> int:
    """Run `[gate] checks` for a session that has a marker. Always returns 0; the decision is JSON."""
    policy, problem = _load(_folder(payload, root))

    if problem:
        emit(
            {
                "systemMessage": printable(
                    f"{PREFIX} the policy could not be read, so no gate check ran: {problem}"
                )
            }
        )

        return 0

    if policy is None:
        return 0

    gate_table = policy.section("gate")
    path = marker_path(policy, _session(payload))
    snapshot = snapshot_path(policy, _session(payload))

    source = policy.resolve(policy.section("build")["source"]).resolve()
    keep = source if source.is_dir() and source != policy.root else None

    current = _fingerprint(policy.root, keep)
    trigger = gate_table["trigger"]

    if trigger == "marker":
        should_run = path.exists()

    elif trigger == "always":
        should_run = True

    else:
        should_run = _read_snapshot(snapshot) != current

    if not should_run:
        return 0

    state = _read_marker(path) or {}
    results = _run_checks(policy, gate_table["checks"])
    failed = [check for check in results if check.status == "failed"]
    unavailable = [check for check in results if check.status == "unavailable"]

    failure_hash = _failure_hash(failed)

    if failed and failure_hash != state.get("failure_hash"):
        blocks = int(state.get("block_count") or 0)

        if blocks >= MAX_BLOCKS_PER_SESSION:
            state["failure_hash"] = failure_hash

            try:
                _write_marker(path, state)

            except OSError:
                pass  # The cap already only warns.

            emit({"systemMessage": printable(_block_cap_reached(results))})

            return 0

        state["blocked_at"] = _now()
        state["failure_hash"] = failure_hash
        state["block_count"] = blocks + 1

        try:
            _write_marker(path, state)

        except OSError as error:
            # A block that cannot be remembered would be repeated without end, so it only warns.
            emit({"systemMessage": printable(_state_problem(error, path, results))})

            return 0

        emit({"decision": "block", "reason": printable(_failed_reason(results))})

        return 0

    _write_snapshot(snapshot, current)

    if failed:
        emit({"systemMessage": printable(_still_failing(results))})

        return 0

    _remove_marker(path)

    nothing_ran = bool(results) and all(check.status == "skipped" for check in results)

    if unavailable or nothing_ran:
        emit({"systemMessage": printable(_unavailable_message(results))})

    return 0


def _failure_material(check: Check) -> str:
    """What makes a failure "the same" one: findings for the leak guard, test names for pytest.

    A pytest summary line contains its own duration (`1 failed in 0.12s`), so hashing the whole output
    would turn every stop into a new failure and block forever. An `OSError` can name a random temp
    path, so the leak guard hashes its finding objects and any `BuildError` text: a new packing
    problem blocks again, while a fresh temp path in an operating system error does not.
    """
    if check.name == "pytest":
        names = PYTEST_FAILURE_PATTERN.findall(check.detail)

        if names:
            return "pytest:" + ",".join(sorted(names))

        return "pytest:" + TIMING_PATTERN.sub("", check.detail).strip()

    if check.name == "leak":
        lines = [
            HASH_SEPARATOR.join((finding.kind, finding.shipped, finding.detail))
            for finding in check.findings
        ]

        if check.pack_error:
            lines.append(HASH_SEPARATOR.join((PACK_ERROR, check.pack_error)))

        if lines:
            return "leak:" + HASH_SEPARATOR.join(sorted(set(lines)))

    return f"{check.name}:{check.detail}"


def _failure_hash(failed: list[Check]) -> str:
    """A stable hash of what failed: a new failure blocks again, the same one only warns."""
    material = "\n".join(_failure_material(check) for check in failed)

    # A name that is not UTF-8 reaches this as a surrogate; `surrogateescape` returns its bytes instead
    # of raising, so a weird file name cannot make the hook crash.
    return hashlib.sha256(material.encode("utf-8", "surrogateescape")).hexdigest()


def _run_checks(policy: Policy, names: list[str]) -> list[Check]:
    """Run the checks in order and stop at the first failure, so a red pytest never buys the next run."""
    timeout = policy.section("gate")["timeout_seconds"]
    results: list[Check] = []

    for position, name in enumerate(names):
        check = _run_one(policy, name, timeout)
        results.append(check)

        if check.status == "failed" and position + 1 < len(names):
            for rest in names[position + 1 :]:
                results.append(
                    Check(rest, "skipped", "not run: an earlier check failed")
                )

            break

    return results


def _run_one(policy: Policy, name: str, timeout: int) -> Check:
    try:
        if name == "pytest":
            return _pytest(policy, timeout)

        if name == "leak":
            return _leak(policy)

    except Exception as error:  # A check that dies must block, not end the hook in a traceback.
        return Check(
            name, "failed", f"the check could not finish: {type(error).__name__}: {error}"
        )

    return Check(name, "skipped", "unknown check name")


def _pytest(policy: Policy, timeout: int) -> Check:
    try:
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-q"],
            cwd=str(policy.root),
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    except subprocess.TimeoutExpired:
        return Check("pytest", "failed", f"timed out after {timeout}s")

    except OSError as error:
        return Check("pytest", "unavailable", f"cannot start pytest: {error}")

    output = (done.stdout or "") + (done.stderr or "")

    if done.returncode == 0:
        return Check("pytest", "ok")

    if "No module named pytest" in output:
        return Check("pytest", "unavailable", "pytest is not installed in this Python")

    if done.returncode == 5 and "no tests ran" in output:
        return Check("pytest", "skipped", "no tests collected")

    return Check("pytest", "failed", f"exit {done.returncode}\n{_tail(output)}")


def _leak(policy: Policy) -> Check:
    """Check the artifact on disk, and a rebuild of the current tree, so a stale zip cannot pass."""
    mode = policy.section("gate")["leak_check"]

    if mode == "never":
        return Check("leak", "skipped", "gate.leak_check is never")

    try:
        config = LeakConfig.from_policy(policy)

    except (LeakGuardError, PolicyError) as error:
        return Check("leak", "unavailable", str(error))

    if not config.private_dir.is_dir():
        return Check(
            "leak", "unavailable", f"private dir not found: {config.private_dir}"
        )

    artifact = policy.delivery_zip()
    findings: list[Finding] = []
    checked: list[str] = []

    if artifact.is_file():
        try:
            artifact_findings, _ = find_leaks(config, artifact)

        except zipfile.BadZipFile as error:
            return Check("leak", "failed", f"the artifact cannot be read: {error}")

        except (LeakGuardError, OSError) as error:
            return Check("leak", "unavailable", str(error))

        findings.extend(artifact_findings)
        checked.append(str(artifact))

    source = policy.resolve(policy.section("build")["source"])
    rebuild_problem = ""
    pack_error = ""

    if policy.section("gate")["rebuild"] and source.is_dir():
        try:
            rebuilt_findings, label = _scan_a_rebuild(policy, config)

        except BuildError as error:
            if not findings:
                return Check(
                    "leak", "failed", f"{PACK_ERROR}: {error}", pack_error=str(error)
                )

            pack_error = str(error)
            rebuild_problem = f"the rebuild did not run: {PACK_ERROR} ({error})"

        except (OSError, LeakGuardError) as error:
            if not findings:
                return Check("leak", "unavailable", f"the rebuild could not run: {error}")

            rebuild_problem = f"the rebuild did not run: {error}"

        else:
            findings.extend(rebuilt_findings)
            checked.append(label)

    if not checked:
        if mode == "always":
            return Check(
                "leak",
                "failed",
                f"gate.leak_check is always and there is nothing to check: {artifact}",
            )

        return Check("leak", "unavailable", f"delivery zip not built yet: {artifact}")

    if findings:
        lines = [f"checked {', '.join(checked)}"]
        lines += [finding.render() for finding in findings]

        if rebuild_problem:
            lines += [
                "the leak was found in the artifact on disk",
                rebuild_problem,
            ]

        return Check("leak", "failed", "\n".join(lines), tuple(findings), pack_error)

    return Check("leak", "ok", f"checked {', '.join(checked)}")


def _scan_a_rebuild(policy: Policy, config: LeakConfig) -> tuple[list[Finding], str]:
    """Pack the current tree into a temporary zip and scan it; the real artifact is not touched."""
    members = collect(policy)

    with tempfile.TemporaryDirectory() as folder:
        destination = Path(folder) / policy.delivery_zip().name
        write_archive(members, destination)
        findings, _ = find_leaks(config, destination)

    label = f"a rebuild of {policy.section('build')['source']}"

    return findings, label


# ---- the words Claude Code shows ----------------------------------------------------------------


def _failed_reason(results: list[Check]) -> str:
    failed = [check for check in results if check.status == "failed"]
    not_run = [
        check.name
        for check in results
        if check.status == "skipped" and check.detail.startswith("not run")
    ]
    lines = [
        f"{PREFIX} {len(failed)} check(s) failed: {', '.join(check.name for check in failed)}."
    ]

    for check in failed:
        lines += ["", f"--- {check.name} ---", check.detail]

    if not_run:
        lines += ["", f"not run after the failure: {', '.join(not_run)}"]

    lines += [
        "",
        "Fix these, then stop again. This gate blocks once per change; the next stop only warns.",
    ]

    return "\n".join(lines)


def _state_problem(error: OSError, path: Path, results: list[Check]) -> str:
    """The warning that replaces a block the gate could not remember. It names the temp fallback only
    when that fallback was the folder tried and refused: not when an override is set, and not when the
    writable default or the fallback itself is where the write just failed."""
    override = os.environ.get(STATE_DIR_VARIABLE, "").strip()
    fallback = _fallback_path()
    refused = ""

    if (
        not override
        and fallback is not None
        and path.parent == DEFAULT_STATE_DIR
        and not _writable(DEFAULT_STATE_DIR)
    ):
        refused = f" The temp fallback {fallback} was refused too."

    lines = [
        f"{PREFIX} a check failed and was NOT blocked: could not write {path}: {error}.{refused} "
        "Fix the failure, and set PRIMER_HOOK_STATE_DIR to a writable folder."
    ]

    for check in results:
        if check.status == "failed":
            lines += ["", f"--- {check.name} ---", check.detail]

    return "\n".join(lines)


def _block_cap_reached(results: list[Check]) -> str:
    """The warning once a session has blocked MAX_BLOCKS_PER_SESSION times."""
    failed = [check for check in results if check.status == "failed"]

    return "\n".join(
        [
            f"{PREFIX} blocked {MAX_BLOCKS_PER_SESSION} times in this session already; "
            "this stop only warns so the session can end.",
            "Fix these before shipping:",
            "",
            *[_tail(check.detail) for check in failed],
        ]
    )


def _still_failing(results: list[Check]) -> str:
    failed = [check for check in results if check.status == "failed"]
    detail = "\n".join(check.detail for check in failed if check.detail)

    return "\n".join(
        [
            f"{PREFIX} still failing: {', '.join(check.name for check in failed)}.",
            "This stop was allowed so the session cannot loop; fix the checks before shipping.",
            "",
            _tail(detail),
        ]
    )


def _unavailable_message(results: list[Check]) -> str:
    unavailable = [check for check in results if check.status == "unavailable"]
    skipped = [
        check
        for check in results
        if check.status == "skipped" and not check.detail.startswith("not run")
    ]
    lines = [f"{PREFIX} part of the gate did not run:"]

    for check in unavailable:
        lines.append(f"  {check.name}: {check.detail}")

    for check in skipped:
        lines.append(f"  {check.name}: {check.detail or 'skipped'}")

    lines.append(
        "This is not a failure of the deliverable. Say in the report what did not run."
    )

    return "\n".join(lines)


# ---- `primer hooks init`: the template -----------------------------------------------------------


def scaffold_hooks(root: Path, force: bool, log: Callable[[str], None] = print) -> int:
    """Copy the hook template into `.primer/hooks/`, and never overwrite an existing `.claude/settings.json`."""
    source = resources.files("primer") / "templates" / "hooks"
    folder = root / ".primer" / "hooks"

    try:
        folder.mkdir(parents=True, exist_ok=True)

        for name in HOOK_FILES:
            target = folder / name

            if target.exists() and not force:
                log(f"{HOOKS_PREFIX} kept existing {target} (use --force to overwrite)")

                continue

            target.write_text(
                (source / name).read_text(encoding="utf-8"), encoding="utf-8"
            )
            log(f"{HOOKS_PREFIX} wrote {target}")

        settings = root / ".claude" / "settings.json"

        if settings.exists():
            log(
                f"{HOOKS_PREFIX} kept existing {settings}: merge .primer/hooks/settings.snippet.json into it by hand"
            )

        else:
            settings.parent.mkdir(parents=True, exist_ok=True)
            settings.write_text(
                (source / "settings.snippet.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            log(f"{HOOKS_PREFIX} wrote {settings}")

    except OSError as error:
        log(f"{HOOKS_PREFIX} {error}")

        return 2

    log(
        f"{HOOKS_PREFIX} next: put the pinned Python in that hook's `command` (for example "
        f"`.venv/bin/python`), then read .primer/hooks/README.md"
    )

    return 0
