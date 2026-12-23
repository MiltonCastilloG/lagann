# lagann v1.0

Minimalistic multi-project worktree and agentic skills hub. Pure Python 3.11+ stdlib CLI, JSON stdout everywhere.

## Commands

```bash
# Create local directories/registry if missing, sync runtime/ skills and agents to hosts, and regenerate lagann.code-workspace
python3 lagann.py sync

# Clone a repo into projects/<name>, detect default branch and JS lockfile install, and register it
python3 lagann.py install-project --url <git-url> [--name <name>]

# Install skills or agents from a local path or git repo into runtime/ and sync hosts
python3 lagann.py install-skill --source <git-url-or-path> [--name <name>] [--type skill|agent]

# Spin up a new worktree, copy whitelisted config files, run post_create, and update the workspace
python3 lagann.py create --project <name> --slug <slug> [--type feature] [--branch <name>] [--skip-pull]

# Resumably merge a worktree into its base branch, push, and tear down the worktree
python3 lagann.py ship --worktree <name-or-path> [--message "<msg>"]

# Remove a worktree along with its local (and optionally remote) branch
python3 lagann.py destroy --worktree <name-or-path> [--keep-remote]

# Output JSON listing registered projects and active worktrees
python3 lagann.py list
```

## Per-project settings

`install-project` adds an entry for each project to `lagann-workspace.json` (gitignored, local to your machine). Edit it to change how `create` sets up that project's worktrees:

```json
"my-app": {
  "path": "projects/my-app",
  "url": "git@github.com:org/my-app.git",
  "default_branch": "main",
  "remote": "origin",
  "copy": ["**/.env", "**/.env.*"],
  "post_create": ["pnpm install --prefer-offline"]
}
```

- `default_branch` — branch new worktrees start from and `ship` merges into.
- `remote` — git remote to pull from and push to.
- `copy` — untracked files to copy from `projects/<name>` into each new worktree, as paths or globs. `**/.env` matches at any depth (handy for monorepos); `.env` matches only the project root. Files git already checked out are never overwritten, and `node_modules` is always skipped.
- `post_create` — shell commands run in order inside each new worktree. `install-project` fills this in from the JS lockfile, if there is one.

Changes apply to worktrees created afterwards, not existing ones. See `lagann-workspace.example.json` for a full file.

## Exit Codes

- `0` — `status: "ok"`
- `2` — paused for user action (`status: "conflict"` or `"uncommitted"`)
- `1` — `status: "error"`

## Tests

```bash
pytest
```
