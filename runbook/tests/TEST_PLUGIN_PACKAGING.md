# test_plugin_packaging.py

> **Add tests here when:** changing `.claude-plugin/plugin.json`, `hooks/hooks.json`, the marketplace entry, the plugin's slash command, or the version the plugin claims.

- **Kind:** pure Python. It reads JSON and the filesystem; nothing is installed and no session is started.
- **Covers:** the manifest is named `primer` in kebab-case; its `version` equals `primer.__version__`, so a
  release cannot ship a plugin that claims another version; every hook argument that contains
  `${CLAUDE_PLUGIN_ROOT}` resolves to a file that exists; `Stop` and `PostToolUse` are both registered; the icon is a square PNG between 512 and 2048 pixels
  and under 2 MB;
  the marketplace entry names the same plugin and points at `./`.
- **Not here:** whether Claude Code loads the plugin. `claude plugin validate .` is the authoritative
  check (it also reports the missing LICENSE the plugin directory requires), and CI has no Claude Code, so
  it stays a command a person runs.
- **Known gaps:** a hook that points at the right file but calls the wrong command is not caught; the
  validator's warnings (icon, LICENSE, `network.hosts`) are not asserted here.
