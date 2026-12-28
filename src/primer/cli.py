"""The `primer` command.

    primer leak [--root DIR] [--target ZIP_OR_DIR]
    primer gate [--mark] [--root DIR]
    primer hooks init [--root DIR] [--force]

`leak` reads the policy of the project folder (`--root`, default the current folder) and checks a
built deliverable zip or folder against everything under that project's `private/`.

Exit code 0 = clean, 1 = a leak was found, 2 = the guard could not run (no policy, a bad policy, a
missing `private/` folder or target). Code 2 means "do not ship" exactly as code 1 does.

`gate` is what a project's own `.claude/settings.json` calls (PostToolUse `--mark`, Stop without it);
it always exits 0 and prints the decision as JSON. See `primer/gate.py`.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from primer import __version__
from primer.build import BuildError, build as build_delivery
from primer.leak import LeakConfig, LeakGuardError, find_leaks, summary_line
from primer.policy import PolicyError, load_policy
from primer.text import printable

PREFIX = "[primer leak]"
BUILD_PREFIX = "[primer build]"


def run_leak(root: Path, target: Path | None) -> int:
    try:
        policy = load_policy(root)

    except PolicyError as error:
        print(f"{PREFIX} policy problem: {error}", file=sys.stderr)

        return 2

    config = LeakConfig.from_policy(policy)

    if not config.private_dir.is_dir():
        print(f"{PREFIX} private dir not found: {config.private_dir}", file=sys.stderr)

        return 2

    if target is None:
        target = policy.delivery_zip()

    try:
        findings, secrets = find_leaks(config, target)

    except (LeakGuardError, OSError) as error:
        print(f"{PREFIX} {error}", file=sys.stderr)

        return 2

    invariant = str(policy.section("delivery")["leak_invariant"]).strip()

    if invariant:
        print(f"{PREFIX} invariant: {invariant}")

    print(printable(f"{PREFIX} {summary_line(secrets, config.private_dir)}"))
    print(printable(f"{PREFIX} scanned target: {target}"))

    if findings:
        print(f"\n{PREFIX} FAIL - {len(findings)} leak(s):\n")

        for finding in findings:
            print(printable("  " + finding.render()))

        print("\nRefusing to ship. Remove the leak or move the file out of the deliverable.")

        return 1

    print(f"{PREFIX} OK - no private/ content in the deliverable.")

    return 0


def run_build(root: Path) -> int:
    """Pack the deliverable the policy names; 0 built, 2 could not build."""
    try:
        policy = load_policy(root)

    except PolicyError as error:
        print(f"{BUILD_PREFIX} policy problem: {error}", file=sys.stderr)

        return 2

    try:
        destination, count = build_delivery(policy)

    except BuildError as error:
        print(f"{BUILD_PREFIX} build failed: {error}", file=sys.stderr)

        return 2

    plural = "file" if count == 1 else "files"
    print(f"{BUILD_PREFIX} built {destination} ({count} {plural})")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="primer", description="Guards for a repository that ships part of itself."
    )
    parser.add_argument("--version", action="version", version=f"primer {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    leak = commands.add_parser(
        "leak", help="assert no private/ content reached the deliverable"
    )
    leak.add_argument("--root", type=Path, default=Path.cwd(), help="project folder")
    leak.add_argument(
        "--target",
        type=Path,
        default=None,
        help="built zip or folder (default: the delivery zip named in the policy, in its publish folder)",
    )

    build = commands.add_parser(
        "build", help="pack the deliverable that `primer leak` then checks"
    )
    build.add_argument("--root", type=Path, default=Path.cwd(), help="project folder")

    gate = commands.add_parser(
        "gate",
        help="Stop-hook driver: run this project's [gate] checks once per change",
    )
    gate.add_argument(
        "--mark",
        action="store_true",
        help="PostToolUse mode: record that this session changed the project",
    )
    gate.add_argument(
        "--root",
        type=Path,
        default=None,
        help="folder to resolve the policy from (default: the hook's cwd)",
    )

    hooks = commands.add_parser(
        "hooks",
        help="write this project's Claude Code hook template (registration is per project)",
    )
    hook_actions = hooks.add_subparsers(dest="action", required=True)
    hook_init = hook_actions.add_parser(
        "init",
        help="copy the hook template into .primer/hooks/ and create .claude/settings.json",
    )
    hook_init.add_argument(
        "--root", type=Path, default=Path.cwd(), help="project folder"
    )
    hook_init.add_argument(
        "--force", action="store_true", help="overwrite existing template files"
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)

    if arguments.command == "leak":
        return run_leak(arguments.root, arguments.target)

    if arguments.command == "build":
        return run_build(arguments.root)

    if arguments.command == "gate":
        from primer.gate import mark, payload_from_stdin, run_gate

        payload = payload_from_stdin()

        if arguments.mark:
            return mark(payload, arguments.root)

        return run_gate(payload, arguments.root)

    if arguments.command == "hooks" and arguments.action == "init":
        from primer.gate import scaffold_hooks

        return scaffold_hooks(arguments.root, arguments.force)

    return 2


if __name__ == "__main__":
    sys.exit(main())
