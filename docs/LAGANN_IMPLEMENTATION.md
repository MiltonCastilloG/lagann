# Lagann v1 — Implementation Plan

Date: 2026-12-19  
Target repository: `/home/castlemill/repositories/lagann`  
Runtime: Python 3.11+ (stdlib only; `pytest` for tests)  
Related: [`LAGANN_DESIGN.md`](LAGANN_DESIGN.md)

---

## 1. Repository Layout

### Committed files

```text
lagann/
├── README.md                        # Overview & CLI quickstart
├── .gitignore                       # Ignores all local state & host adapter dirs
├── lagann.py                        # Executable CLI entrypoint
├── lagann-workspace.example.json    # Committed template
├── lagann/
│   ├── __init__.py
│   ├── cli.py                       # Argparse subcommand dispatch, JSON output, exit codes
│   ├── registry.py                  # Load/save lagann-workspace.json & resolve worktree owner
│   ├── git_ops.py                   # Git subprocess wrappers, ref/merge/conflict checks
│   ├── workspace.py                 # Regenerate lagann.code-workspace
│   ├── host_sync.py                 # Link/copy runtime/ into .cursor/, .claude/, .agents/
│   └── commands/
│       ├── __init__.py
│       ├── sync.py                  # `sync` command
│       ├── install_project.py       # `install-project` command
│       ├── install_skill.py         # `install-skill` command
│       ├── create_worktree.py       # `create` command
│       ├── ship_worktree.py         # `ship` command
│       ├── destroy_worktree.py      # `destroy` command
│       └── list_items.py            # `list` command
└── tests/
    ├── conftest.py                  # Throwaway local bare repo & workspace fixtures
    ├── test_sync.py
    ├── test_install_project.py
    ├── test_install_skill.py
    ├── test_create_worktree.py
    ├── test_ship_worktree.py
    ├── test_destroy_worktree.py
    └── test_list.py
```

### Gitignored local state (created on demand)

- `lagann-workspace.json` — local project registry
- `lagann.code-workspace` — generated multi-root IDE workspace
- `projects/` — cloned base checkouts (`projects/<name>`)
- `worktrees/` — active worktrees (`worktrees/<project>-<slug>`)
- `runtime/` — locally installed skills (`runtime/skills/<name>/SKILL.md`) and agents (`runtime/agents/<name>.md`)
- `.cursor/`, `.claude/`, `.agents/` — generated host adapter links/files

---

## 2. Config & Data Shapes (JSON)

### `lagann-workspace.json`
- `version`: integer (`1`).
- `projects`: object keyed by kebab-case project name. Each entry has:
  - `path`: path relative to Lagann root (`"."` for `lagann`, `"projects/<name>"` for cloned projects).
  - `url`: git remote URL (optional; omitted for self).
  - `default_branch`: string (e.g. `"main"`, `"dev"`).
  - `remote`: string (default `"origin"`).
  - `copy`: list of relative file paths or globs (default `[".env", ".env.*"]` for installed projects, `[]` for self).
  - `post_create`: list of shell commands to run inside new worktrees.

### `lagann.code-workspace`
- `folders`: `Lagann` (`path: "."`) followed by sorted git worktrees directly under `worktrees/`.
- `settings`: `git.autoRepositoryDetection: true`.

### CLI Output & Exit Codes
- Every command prints a single JSON object to stdout containing at minimum `status`: `"ok" | "conflict" | "uncommitted" | "error"`.
- Exit codes:
  - `0` — completed (`status: "ok"`)
  - `2` — paused for user action (`status: "conflict"` or `"uncommitted"`)
  - `1` — error (`status: "error"`)

---

## 3. CLI Commands & Module Mapping

All commands run via `python3 lagann.py <command> [options]`. Root directory is resolved relative to `lagann.py`.

| Command | Module | Options | Behavior |
|---|---|---|---|
| `sync` | `lagann/commands/sync.py` | *(none)* | Checks `git` is available; creates `projects/`, `worktrees/`, `runtime/skills/`, `runtime/agents/`; writes stub `lagann-workspace.json` (with self entry `lagann`) if absent; links `runtime/` into `.cursor/{skills,agents}`, `.claude/{skills,agents}`, and `.agents/skills` (relative symlinks with copy fallback) and renders `runtime/agents/*.md` into `.agents/agents/*.md` with Antigravity frontmatter (`name`, `description`, `subagent: true`, `mainAgent: false`); regenerates `lagann.code-workspace`. Writes no `CLAUDE.md`, `GEMINI.md`, or `.mdc` files. |
| `install-project` | `lagann/commands/install_project.py` | `--url <git-url>` (required), `--name <name>` (optional) | Derives kebab-case name from URL if omitted; refuses invalid names or collisions in registry/`projects/`; clones into `projects/<name>`; detects `default_branch` (`origin/HEAD`, fallback to checked-out branch); detects JS lockfile (`pnpm-lock.yaml` → `pnpm install --prefer-offline`, `package-lock.json` → `npm install`, `yarn.lock` → `yarn install`, none → `[]`) and runs install once in base checkout; updates `lagann-workspace.json` (bootstrapping stub if absent). On any post-clone failure, removes `projects/<name>` and restores original JSON. |
| `install-skill` | `lagann/commands/install_skill.py` | `--source <git-url-or-path>` (required), `--name <name>` (optional), `--type skill\|agent` (optional), `--force` (optional) | Accepts a local directory/file or git URL (cloned to a temp dir). Auto-detects layout: directory with `SKILL.md` → `runtime/skills/<name>/`; single `.md` file → `runtime/agents/<name>.md`; repo containing `skills/` and/or `agents/` directories → copies each flat entry into `runtime/skills/` and `runtime/agents/`. Refuses overwriting existing entries unless `--force` is set. Runs `host_sync` afterward. |
| `create` | `lagann/commands/create_worktree.py` | `--project <name>` (required), `--slug <slug>` (required), `--type feature\|fix\|chore\|docs\|refactor\|test\|perf` (default `feature`), `--branch <name>` (optional override), `--skip-pull` (optional) | Validates project exists and slug is kebab-case; refuses existing `worktrees/<project>-<slug>` or checked-out branch; switches base checkout to `<default_branch>` and pulls (warns rather than failing if pull fails, skipped with `--skip-pull`); runs `git worktree add -b <branch> <rel_path> <default_branch>`; expands and copies `copy` globs from base checkout (warns on missing); runs `post_create` commands in new worktree (leaves worktree in place on failure for inspection); regenerates `lagann.code-workspace`. |
| `ship` | `lagann/commands/ship_worktree.py` | `--worktree <name-or-path>` (required), `--message "<msg>"` (optional) | Resolves worktree relative to Lagann root and finds owning project via `git rev-parse --git-common-dir` matched to registry relative `path`; refuses `<default_branch>`, `main`, or `master`. **Resumable:** inspects `MERGE_HEAD` in worktree/base checkout (commits if staged, exits `2` if unmerged) and already-merged/pushed refs to continue from the exact stopping point. Steps: (1) commit if dirty (requires `--message`, else exit `2` with `uncommitted` + file list); (2) fetch & merge `<remote>/<base>` into worktree (exit `2` on conflict); (3) push feature branch; (4) in base checkout, exit `2` (`uncommitted`) if dirty with no `MERGE_HEAD`, otherwise verify/checkout `<base>`, `merge --ff-only <remote>/<base>`, `merge --no-ff <feature>` (exit `2` on conflict), push `<base>`; (5) remove worktree, prune, delete local feature branch (keep remote), regenerate `lagann.code-workspace`. |
| `destroy` | `lagann/commands/destroy_worktree.py` | `--worktree <name-or-path>` (required), `--keep-remote` (optional) | Resolves worktree under `worktrees/` (falling back to scanning registered projects' `git worktree list` if the folder was already deleted); refuses paths outside `worktrees/` and refuses default branches. Idempotently deletes `<remote>/<branch>` (unless `--keep-remote` or absent), removes worktree (`--force`), prunes, deletes local branch (`-D`), and regenerates `lagann.code-workspace`. |
| `list` | `lagann/commands/list_items.py` | *(none)* | Returns JSON listing registered `projects` (name, relative path, `default_branch`) and active `worktrees` under `worktrees/` (name, relative path, owning project, branch) discovered via `lagann-workspace.json` and `git worktree list`. |

---

## 4. Test Plan (`pytest`, Offline)

All tests run against throwaway local bare `origin.git` repos in `tmp_path` (no network calls):

| Test file | Coverage |
|---|---|
| `tests/test_sync.py` | Dir & stub JSON creation, symlink + copy fallback for Cursor/Claude/Antigravity, Antigravity agent frontmatter rendering, `.code-workspace` generation, confirms no `CLAUDE.md`/`GEMINI.md`/`.mdc` written |
| `tests/test_install_project.py` | Clone, default branch detection, lockfile install selection, JSON update, collision refusal, full rollback of clone + JSON on failure |
| `tests/test_install_skill.py` | Local skill dir, local agent `.md`, local git repo with `skills/` + `agents/`, overwrite refusal vs. `--force`, automatic host sync |
| `tests/test_create_worktree.py` | Worktree + branch creation, `--branch` override, `copy` glob expansion & missing-file warnings, `post_create` execution, `.code-workspace` update, duplicate & bad-slug refusal |
| `tests/test_ship_worktree.py` | Happy path (cloned & self project), `uncommitted` exit `2` vs. `--message`, conflict → resolve → resume in both worktree and base checkout (both staged `MERGE_HEAD` and already-committed), default-branch refusal |
| `tests/test_destroy_worktree.py` | Remote + local branch + worktree deletion, `--keep-remote`, idempotent re-run when folder already gone, refusal on default branch or path outside `worktrees/` |
| `tests/test_list.py` | Lists registered projects and active worktrees accurately, including hyphenated project names |
