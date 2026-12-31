# Optional CodeGraph Integration

[Back to README](../../README.md)

`rtree-workflow` does not bundle, install, or enable CodeGraph by default. CodeGraph is a separate code-intelligence tool (local symbol index plus an optional MCP server) that some teams run alongside their coding agent. You can adopt `rtree-workflow` without it; nothing in `rtree setup`, `rtree validate`, or the `rtree-workflow` skill requires it.

If you want to use CodeGraph in a repository managed by `rtree-workflow`, configure the pieces below manually.

## 1. Install CodeGraph and build the local index

1. Install the CodeGraph CLI following its upstream installation instructions so that the `codegraph` executable is available on your `PATH`.
2. In your repository root (on the `rtree-workflow` development branch), initialize its local index:

   ```sh
   codegraph init
   ```

   This creates a `.codegraph/` directory at the repository root containing the local index and metadata. Regenerate or refresh it as your codebase changes, following CodeGraph's own commands.

## 2. Add `codegraph serve --mcp` to your Coding Agent host

In your Coding Agent host's MCP configuration file, add a `codegraph` server entry running `codegraph serve --mcp`:

```json
{
  "mcpServers": {
    "codegraph": {
      "command": "codegraph",
      "args": ["serve", "--mcp"]
    }
  }
}
```

Restart your Coding Agent client after saving the configuration. CodeGraph runs independently as its own external process alongside `rtree-workflow`'s CLI.

## 3. Optional environment variable: `CODEGRAPH_MCP_TOOLS`

CodeGraph's MCP server accepts the `CODEGRAPH_MCP_TOOLS` environment variable to limit which tools it exposes to your agent. Keeping the exposed tool list small saves per-turn tool-definition context.

Pass it in the `env` block of the `codegraph` entry in your MCP client configuration (or in the shell environment that launches your client):

```json
{
  "mcpServers": {
    "codegraph": {
      "command": "codegraph",
      "args": ["serve", "--mcp"],
      "env": {
        "CODEGRAPH_MCP_TOOLS": "<comma-separated-tool-names>"
      }
    }
  }
}
```

Replace `<comma-separated-tool-names>` with the exact tool names supported by your installed CodeGraph version (check CodeGraph's own documentation for the accepted list). If you omit `CODEGRAPH_MCP_TOOLS`, CodeGraph uses its own default tool set.

## 4. Keep `.codegraph/` out of public releases

`rtree-workflow` ships with `publish_policy.deny_paths` set to `[]`, so `.codegraph/` is **not** excluded automatically until you declare it.

Ignore `.codegraph/` in `.gitignore` so the generated index is never committed. If `.codegraph/` is tracked in your `rtree-workflow` branch, or if you want an extra deterministic guard when projecting public releases, add `".codegraph/**"` to `publish_policy.deny_paths` in `.rtree/.manifest.json`:

```json
{
  "publish_policy": {
    "deny_paths": [
      ".codegraph/**"
    ]
  }
}
```

If you also keep internal docs in `deny_paths`, combine them in one array:

```json
{
  "publish_policy": {
    "deny_paths": [
      ".codegraph/**",
      "docs/internal/**"
    ]
  }
}
```

After editing `.rtree/.manifest.json`:

```sh
git add .rtree/.manifest.json .gitignore
git commit -m "chore: exclude code index from public releases"
rtree validate
rtree publish --dry-run
```

With `".codegraph/**"` in `publish_policy.deny_paths`:

- `rtree publish` automatically strips `.codegraph/` from the projected public tree and blocks public Markdown links pointing into it.
- `pre-push` blocks direct pushes to unregistered (public) remotes whose commits contain `.codegraph/`.
- Private backup remotes registered in `git config --local --get-all rtree.privateBackupRemote` still bypass content audit by design; `rtree push` always pushes the clean publish branch.

## Removing the integration later

1. Remove the `codegraph` block from your Coding Agent host's MCP config and restart the client.
2. Remove `".codegraph/**"` from `publish_policy.deny_paths` in `.rtree/.manifest.json` (or leave it — keeping the exclusion is harmless if the directory no longer exists).
3. Delete the local `.codegraph/` directory and its `.gitignore` entry if you no longer use CodeGraph.
4. Run `rtree validate` to confirm everything is clean.
