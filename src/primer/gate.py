"""`primer gate`: the command a project's own Stop hook calls.

Registration belongs to the project (`<project>/.claude/settings.json`); this module is what that
file runs. Design and rationale: README.md, "The Stop gate". Two entry points, both fed Claude Code's
hook JSON on stdin:

    primer gate --mark    PostToolUse: remember that this session touched the project
    primer gate           Stop: run the policy's `[gate]` checks when that marker exists

Fail **closed** on a failing check (block once, then warn), fail **open and loudly** when a check could
not run. A hook with no policy above the cwd, no marker, or unreadable input says nothing and exits 0:
it is registered for every session in the project and must not interfere with the others.

The marker is per (session, project id) — decision D4 — so a repository with several projects gates
only the one this session edited, and a docs-only session costs nothing (no marker, no run).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path
from typing import Any, Callable

from primer.leak import LeakConfig, LeakGuardError, find_leaks
from primer.policy import Policy, PolicyError, PolicyNotFound, load_policy

PREFIX = "[primer gate]"
HOOKS_PREFIX = "[primer hooks]"
STATE_DIR_VARIABLE = "PRIMER_HOOK_STATE_DIR"
DEFAULT_STATE_DIR = Path.home() / ".cache" / "primer" / "state"
TAIL_LINES = 40
MARKED_PATHS = 200
NOT_BUILT = ("format", "style", "names")
HOOK_FILES = ("README.md", "settings.snippet.json")


@dataclass(frozen=True)
class Check:
    """One entry of the policy's `[gate] checks` after it ran (or did not)."""

    name: str
    status: str  # ok | failed | skipped | unavailable.
    detail: str = ""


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


def state_directory() -> Path:
    override = os.environ.get(STATE_DIR_VARIABLE, "").strip()

    if override:
        return Path(override).expanduser()

    return DEFAULT_STATE_DIR


def _slug(value: object) -> str:
    cleaned = "".join(
        character if character.isalnum() or character in "-_" else "-"
        for character in str(value or "unknown")
    )
    return cleaned.strip("-")[:64] or "unknown"


def marker_path(policy: Policy, session: str) -> Path:
    """`<state dir>/<session>-<delivery id>.json`: one marker per (session, delivery)."""
    delivery = policy.section("delivery")["id"]

    return state_directory() / f"{_slug(session)}-{_slug(delivery)}.json"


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
                "systemMessage": f"{PREFIX} the policy could not be read, so no gate check ran: {problem}"
            }
        )

        return 0

    if policy is None:
        return 0

    path = marker_path(policy, _session(payload))
    state = _read_marker(path)

    if state is None:
        return 0

    results = _run_checks(policy, policy.section("gate")["checks"])
    failed = [check for check in results if check.status == "failed"]
    unavailable = [check for check in results if check.status == "unavailable"]

    if failed and not state.get("blocked_at"):
        state["blocked_at"] = _now()

        try:
            _write_marker(path, state)

        except OSError:
            pass

        emit({"decision": "block", "reason": _failed_reason(results)})

        return 0

    _remove_marker(path)

    if failed:
        emit({"systemMessage": _still_failing(results)})

        return 0

    nothing_ran = bool(results) and all(check.status == "skipped" for check in results)

    if unavailable or nothing_ran:
        emit({"systemMessage": _unavailable_message(results)})

    return 0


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
    if name in NOT_BUILT:
        return Check(name, "skipped", "no engine for this check yet (schema only)")

    if name == "pytest":
        return _pytest(policy, timeout)

    if name == "leak":
        return _leak(policy)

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

    return Check("pytest", "failed", f"exit {done.returncode}\n{_tail(output)}")


def _leak(policy: Policy) -> Check:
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

    target = policy.delivery_zip()

    if not target.is_file():
        if mode == "always":
            return Check(
                "leak",
                "failed",
                f"gate.leak_check is always and there is no delivery zip: {target}",
            )

        return Check("leak", "unavailable", f"delivery zip not built yet: {target}")

    try:
        findings, _ = find_leaks(config, target)

    except (LeakGuardError, OSError) as error:
        return Check("leak", "unavailable", str(error))

    if findings:
        return Check(
            "leak", "failed", "\n".join(finding.format() for finding in findings)
        )

    return Check("leak", "ok")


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
        check.name
        for check in results
        if check.status == "skipped" and not check.detail.startswith("not run")
    ]
    lines = [f"{PREFIX} part of the gate did not run:"]

    for check in unavailable:
        lines.append(f"  {check.name}: {check.detail}")

    if skipped:
        lines.append(f"  not checked by this build: {', '.join(skipped)}")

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
