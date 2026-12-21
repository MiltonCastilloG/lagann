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

## Exit Codes

- `0` — `status: "ok"`
- `2` — paused for user action (`status: "conflict"` or `"uncommitted"`)
- `1` — `status: "error"`

## Tests

```bash
pytest
```
