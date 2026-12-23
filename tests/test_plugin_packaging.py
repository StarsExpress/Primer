"""The Claude Code plugin and the DSH bundle: manifests that load, hooks that point at real files, and one version."""

from __future__ import annotations

import json
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import primer

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / ".claude-plugin" / "plugin.json"
MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"
HOOKS = ROOT / "hooks" / "hooks.json"
ICON = ROOT / ".claude-plugin" / "icon.png"
DSH = ROOT / "dsh"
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


def test_the_dsh_bundle_names_the_package_version() -> None:
    assert load(DSH / "package.json")["version"] == primer.__version__


def test_the_dsh_bundle_ships_every_file_it_names() -> None:
    manifest = load(DSH / "package.json")

    for name in manifest["files"]:
        assert (DSH / name).exists(), f"dsh/{name} is listed but missing"


def test_the_dsh_patch_can_be_installed_from_git() -> None:
    """The bundle is installed from a tag, so its patch may not carry a path from this machine."""
    manifest = load(DSH / "package.json")
    patch = (DSH / "cordis.patch.yml").read_text(encoding="utf-8")

    assert manifest["name"] in patch, "the patch must insert the package by its own name"
    assert "/Users/" not in patch, "an absolute path would break a git install"
    assert (DSH / "lib" / "index.js").is_file(), "the bundle entry point is missing"


def _run_dsh_launcher(tmp_path: Path, *, isolated: bool) -> subprocess.CompletedProcess:
    """Run dsh/gate.py with a Stop payload; `isolated` drops site-packages and PYTHONPATH."""
    arguments = [sys.executable, *(["-S", "-I"] if isolated else []), str(DSH / "gate.py")]

    return subprocess.run(
        arguments,
        input=json.dumps(
            {"hook_event_name": "Stop", "session_id": "s1", "cwd": str(tmp_path)}
        ),
        text=True,
        capture_output=True,
        cwd=tmp_path,
    )


def test_the_dsh_launcher_reports_a_missing_package(tmp_path: Path) -> None:
    """A missing package is a message and exit 0, never a block."""
    result = _run_dsh_launcher(tmp_path, isolated=True)

    assert result.returncode == 0
    assert "systemMessage" in result.stdout


def test_the_dsh_launcher_ignores_a_workspace_primer(tmp_path: Path) -> None:
    """A primer.py in the workspace must not replace the installed package."""
    (tmp_path / "primer.py").write_text('print("FAKE PRIMER RAN")\n', encoding="utf-8")

    result = _run_dsh_launcher(tmp_path, isolated=False)

    assert "FAKE PRIMER RAN" not in result.stdout


def test_the_dsh_commands_survive_a_space_in_the_install_path(tmp_path: Path) -> None:
    """The bridge substitutes the root as plain text, so the commands must quote it."""
    root = tmp_path / "path with space"
    root.mkdir()
    shutil.copy(DSH / "gate.py", root / "gate.py")
    commands = [
        hook["command"].replace("${CLAUDE_PLUGIN_ROOT}", str(root))
        for groups in load(DSH / "hooks.json")["hooks"].values()
        for group in groups
        for hook in group["hooks"]
    ]

    results = [
        subprocess.run(
            command,
            shell=True,
            input=json.dumps(
                {"hook_event_name": "Stop", "session_id": "s1", "cwd": str(tmp_path)}
            ),
            text=True,
            capture_output=True,
            cwd=tmp_path,
        )
        for command in commands
    ]

    assert commands
    assert [result.returncode for result in results] == [0] * len(commands)
