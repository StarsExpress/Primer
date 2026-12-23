/**
 * Primer's DSH bundle: mounts the Claude Code hooks bridge with the `hooks.json` and launcher that
 * ship next to this module.
 *
 * The bridge reads its `configPath` with `readFileSync`, so the path has to be absolute and has to be
 * known before the config is read. Deriving it from `import.meta.url` is what lets the bundle be
 * installed from git — a pinned tag or commit — with no absolute path in the patch and no checkout.
 * The same directory is passed as `pluginRoot`, so `${CLAUDE_PLUGIN_ROOT}` resolves `gate.py` by
 * absolute path and the workspace is never on `sys.path`.
 *
 * @module @primer/dsh-plugin-primer
 */

import { dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

import * as bridge from '@deepseek-ai/dsh-hooks-claude-code'

/** The row id the profile patch inserts; unique from the dev bridge's `primer-hooks`. */
export const name = 'primer-gate'

/** The bridge injects these; the wrapper only mounts it. */
export const inject = bridge.inject

/** `hooks.json` next to this file, resolved inside the installed package, not the session's cwd. */
const CONFIG_PATH = fileURLToPath(new URL('../hooks.json', import.meta.url))

/** The bundle root, so `${CLAUDE_PLUGIN_ROOT}` resolves `gate.py` without a trailing slash. */
const PLUGIN_ROOT = dirname(CONFIG_PATH)

/**
 * Mount the bridge with the bundled hook config and plugin root.
 *
 * `projectDir` is left alone on purpose: the bridge then uses the session's workspace, so the hook
 * checks the repository the agent is working in rather than the one that built the bundle.
 */
export function apply(ctx) {
  ctx.plugin(bridge, { configPath: CONFIG_PATH, pluginRoot: PLUGIN_ROOT })
}
