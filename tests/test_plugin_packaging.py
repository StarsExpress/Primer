"""The Claude Code plugin: a manifest that loads, hooks that point at real files, and one version."""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path

import primer

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / ".claude-plugin" / "plugin.json"
MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"
HOOKS = ROOT / "hooks" / "hooks.json"
ICON = ROOT / ".claude-plugin" / "icon.png"
PLUGIN_ROOT = "${CLAUDE_PLUGIN_ROOT}/"


def load(path: Path) -> dict:
    """One JSON file of the plugin."""
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_manifest_names_the_package_version() -> None:
    manifest = load(MANIFEST)

    assert manifest["name"] == "primer"
    assert manifest["version"] == primer.__version__


def test_the_manifest_name_is_kebab_case() -> None:
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", load(MANIFEST)["name"])


def test_every_hook_argument_points_at_a_file_that_exists() -> None:
    missing = []

    for groups in load(HOOKS)["hooks"].values():
        for group in groups:
            for hook in group["hooks"]:
                for argument in [*hook.get("args", []), hook.get("command", "")]:
                    if PLUGIN_ROOT not in argument:
                        continue

                    path = ROOT / argument.split(PLUGIN_ROOT, 1)[1]

                    if not path.is_file():
                        missing.append(argument)

    assert not missing, "hooks point at files that do not exist:\n  " + "\n  ".join(missing)


def test_the_stop_gate_and_the_mark_are_registered() -> None:
    hooks = load(HOOKS)["hooks"]

    assert "Stop" in hooks
    assert "PostToolUse" in hooks


def test_the_marketplace_lists_this_plugin() -> None:
    entry = load(MARKETPLACE)["plugins"][0]

    assert entry["name"] == load(MANIFEST)["name"]
    assert entry["source"] == "./"


def test_the_icon_meets_the_directory_limits() -> None:
    data = ICON.read_bytes()

    assert data.startswith(b"\x89PNG\r\n\x1a\n")

    width, height = struct.unpack(">II", data[16:24])

    assert width == height
    assert 512 <= width <= 2048
    assert len(data) < 2_000_000
