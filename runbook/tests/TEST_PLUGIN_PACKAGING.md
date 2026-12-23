# test_plugin_packaging.py

> **Add tests here when:** changing `.claude-plugin/plugin.json`, `hooks/hooks.json`, the marketplace entry, the plugin's slash command, the version the plugin claims, or the `dsh/` bundle.

- **Kind:** mostly pure Python. It reads JSON and the filesystem; nothing is installed and no session is
  started. Two tests run `dsh/gate.py` in a subprocess to check its missing-package and shadowing
  behavior, still without installing anything.
- **Covers:** the manifest is named `primer` in kebab-case; its `version` equals `primer.__version__`, so a
  release cannot ship a plugin that claims another version; every hook argument that contains
  `${CLAUDE_PLUGIN_ROOT}` resolves to a file that exists; `Stop` and `PostToolUse` are both registered; the icon is a square PNG between 512 and 2048 pixels
  and under 2 MB;
  the marketplace entry names the same plugin and points at `./`; the `dsh/` bundle's version equals
  `primer.__version__`, ships every file its manifest names, and its patch names the package with no
  absolute path, so a pinned tag or commit install works; `dsh/gate.py` reports a missing package with a
  `systemMessage` and exit 0, a `primer.py` in the workspace does not replace the installed package, and both hook commands, run
  through a shell with the plugin root set to a folder whose name has a space, exit 0.
- **Not here:** whether Claude Code loads the plugin. `claude plugin validate .` is the authoritative
  check (it also reports the missing LICENSE the plugin directory requires), and CI has no Claude Code, so
  it stays a command a person runs. Whether the `dsh/` bundle mounts in a real DSH session is not tested
  here either.
- **Known gaps:** a hook that points at the right file but calls the wrong command is not caught; the
  validator's warnings (icon, LICENSE, `network.hosts`) are not asserted here; the DSH bundle is checked
  by shape and by running its launcher directly, not by installing it into a profile, and the bridge's
  `systemMessage` is logged but not surfaced to the user, so that path is unverified.
