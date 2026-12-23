# Lagann v1 — Design

Date: 2026-12-19  
Status: **Design spec**  
Related: [`LAGANN_IMPLEMENTATION.md`](LAGANN_IMPLEMENTATION.md)

---

## Purpose

**Lagann** is a standalone, minimalistic multi-project worktree and skills hub. It manages cloned projects, isolated git worktrees, `.code-workspace` generation, and local skill/agent syncing across hosts (Cursor, Claude Code, Antigravity).

---

## Design Principles

1. **Minimalistic & pure CLI:** Lagann runs entirely from the command line (`python3 lagann.py <command>`). It ships **no bundled AI skills**, no orchestrator agent, and no always-on host instruction files (`CLAUDE.md`, `GEMINI.md`, `.cursor/rules/`). Agentic worktree management is just another optional skill you can install later.
2. **Zero runtime dependencies:** Python 3.11+ standard library only (`pytest` for tests only).
3. **One data format (JSON):** JSON everywhere — local registry (`lagann-workspace.json`), generated workspace (`lagann.code-workspace`), and all CLI stdout.
4. **Clean separation of repo vs. local state:** Projects, worktrees, installed skills/agents (`runtime/`), host adapter folders (`.cursor/`, `.claude/`, `.agents/`), and local configs are all gitignored so daily use never dirties the Lagann repository.

---

## Core Capabilities (v1)

- **Bootstrap & host sync (`sync`):** Creates local directories and stub registry if missing, links `runtime/` skills and agents into Cursor, Claude Code, and Antigravity (copy fallback when symlinks are unavailable), and regenerates `lagann.code-workspace`.
- **Project onboarding (`install-project`):** Clones a repo into `projects/<name>`, detects default branch and JS lockfile install command, runs initial install once, registers the project in `lagann-workspace.json`, and rolls back cleanly on failure.
- **Skill installation (`install-skill`):** Installs skills or agents from a git URL or local path into the local gitignored `runtime/` directory and re-syncs host links.
- **Worktree lifecycle (`create`, `ship`, `destroy`, `list`):**
  - `create` spins up `worktrees/<project>-<slug>` on `<type>/<slug>`, copies whitelisted untracked config files, and runs `post_create` commands.
  - `ship` deterministically and resumable-merges a finished worktree into its base branch, pushes, and tears down the worktree. On merge conflicts or uncommitted changes (without `--message`), it pauses cleanly (exit `2`) and resumes when re-run.
  - `destroy` idempotently removes a worktree plus its remote and local branches (for PR-gated repos in v1, push from the worktree normally and clean up with `destroy --keep-remote` after merge).
  - `list` reports registered projects and active worktrees directly from the registry and git.

---

## Safety Guardrails

Keep guardrails **disaster-only** with zero daily friction:

- `destroy` refuses paths outside `worktrees/` and refuses default branches (`<base>`, `main`, `master`).
- `ship` refuses default branches and never resolves merge conflicts silently — it leaves conflict markers intact and exits `2` so the user (or an agent in context) can resolve them and re-run `ship`.
- `install-project` rolls back the clone and `lagann-workspace.json` on any failure.
- `copy` is strictly for whitelisted untracked config files (e.g. `**/.env`, `**/.env.*`, matching at any depth); files git already checked out are left alone — never copy or symlink `node_modules` across worktrees.
- Never use `git push --force`, `git reset --hard`, or `git clean`.

---

## Explicit Non-Goals (v1)

- No bundled AI skills — conflict resolution and agentic workflows live outside Lagann's core.
- No separate task-tracking database or dashboard — worktrees are discovered directly from git and `lagann-workspace.json`.
- No top-level orchestrator agent or always-on host rules.

---

## Deferred Backlog

- `--pr` mode in `ship` (push feature branch without merging into `<base>` for branch-protected repos).
- User-global host sync (`sync --global` to `~/.cursor`, `~/.claude`, `~/.gemini`).
- Skill removal/update commands (`uninstall-skill`, `update-skills`) and optional skill manifest.
