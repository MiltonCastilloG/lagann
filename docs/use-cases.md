# Lagann v1 — Use Cases & Test Checklist

Date: 2026-12-19  
Status: **Draft checklist**  
Related: [`LAGANN_DESIGN.md`](LAGANN_DESIGN.md) · [`LAGANN_IMPLEMENTATION.md`](LAGANN_IMPLEMENTATION.md)

Concrete scenarios Lagann v1 must handle, structured by command so each item maps directly to implementation logic and offline `pytest` cases.

---

## 1. Global CLI & Safety Invariants

- [ ] **Root resolution from any CWD:** Running `python3 /path/to/lagann.py <command>` from another working directory resolves `lagann-workspace.json`, `projects/`, `worktrees/`, `runtime/`, and host dirs relative to `lagann.py`.
- [ ] **Single JSON stdout contract:** Every command emits a single valid JSON object to stdout with at least `"status": "ok" | "conflict" | "uncommitted" | "error"`.
- [ ] **Exit code mapping:** `0` for `ok`, `2` for `conflict` or `uncommitted`, `1` for `error`.
- [ ] **Lean errors by default:** CLI misuse (overriding `argparse`'s exit `2`) and known/expected errors (git failures, collisions, not found, safety refusals) emit lean JSON (`{"status": "error", "error": "<short message>"}`) and exit `1`. Detailed diagnostics (e.g., traceback / raw stderr) are included only for unaccounted/unexpected errors.
- [ ] **No destructive git commands:** Implementation never invokes `git push --force`, `git reset --hard`, or `git clean`.

---

## 2. `sync` — Bootstrap & Host Sync (`tests/test_sync.py`)

- [ ] **Fresh bootstrap:** On a clean repo, creates `projects/`, `worktrees/`, `runtime/skills/`, `runtime/agents/`, stub `lagann-workspace.json` (`{"version": 1, "projects": {}}`), and `lagann.code-workspace`. Returns `ok` (`0`).
- [ ] **Idempotent re-run:** Re-running `sync` preserves existing `lagann-workspace.json` entries and existing files in `projects/`, `worktrees/`, and `runtime/`.
- [ ] **Symlink host sync:** Creates relative symlinks from `runtime/skills/*` into `.cursor/skills/`, `.claude/skills/`, and `.agents/skills/`, and from `runtime/agents/*.md` into `.cursor/agents/` and `.claude/agents/`. Replaces managed target entries cleanly; returns lean `error` (`1`) on OS/permission failures.
- [ ] **Copy fallback:** When symlink creation raises an OS/permission error, falls back to copying the skill dirs / agent files into the host adapter directories and still succeeds (`0`).
- [ ] **Antigravity agent rendering:** Renders each `runtime/agents/<name>.md` into `.agents/agents/<name>.md` with Antigravity frontmatter (`name`, `description`, `subagent: true`, `mainAgent: false`), stripping/merging any existing `---` header to avoid duplicate blocks without validating user content.
- [ ] **Workspace file generation:** Writes `lagann.code-workspace` with `Lagann` (`path: "."`) first, followed by sorted git worktrees directly under `worktrees/`, and `settings["git.autoRepositoryDetection"] = true`. Ignores non-git directories under `worktrees/`.
- [ ] **Zero host rule files:** Confirms `CLAUDE.md`, `GEMINI.md`, and `.cursor/rules/*.mdc` are not written.

---

## 3. `install-project` — Project Onboarding (`tests/test_install_project.py`)

- [ ] **Clone with derived or explicit name:** `--url <url>` derives the name from the repo basename (stripping `.git`), or uses `--name <name>` if provided; clones into `projects/<name>` and registers the project in `lagann-workspace.json` (bootstrapping stub JSON if absent).
- [ ] **Default branch detection:** Detects `default_branch` via `origin/HEAD` (e.g., `main` or `dev`), falling back to the checked-out branch if `origin/HEAD` is unset.
- [ ] **JS lockfile detection & initial install:**
  - `pnpm-lock.yaml` → sets `post_create: ["pnpm install --prefer-offline"]` and runs it once in `projects/<name>`.
  - `package-lock.json` → sets `post_create: ["npm install"]` and runs it once.
  - `yarn.lock` → sets `post_create: ["yarn install"]` and runs it once.
  - No JS lockfile → sets `post_create: []` and skips install.
- [ ] **Default config fields:** New entry includes `path: "projects/<name>"`, `url`, `default_branch`, `remote: "origin"`, `copy: ["**/.env", "**/.env.*"]`, and `post_create`.
- [ ] **Path-safe name check:** Only rejects path-unsafe names (empty, `.`, `..`, `/`, `\`, whitespace) so `projects/<name>` stays inside `projects/`; trusts the user's `--name` otherwise.
- [ ] **Collision refusal:** Returns lean `error` (`1`) if `<name>` already exists in `lagann-workspace.json` or `projects/<name>` already exists on disk, leaving existing state untouched.
- [ ] **Clone & post-clone failure rollback:** Unreachable `--url` or any failed post-clone step (e.g., initial install fails) removes `projects/<name>`, restores original `lagann-workspace.json`, and returns lean `error` (`1`).

---

## 4. `install-skill` — Skill & Agent Installation (`tests/test_install_skill.py`)

- [ ] **Local skill directory:** `--source <dir>` containing `SKILL.md` copies the directory to `runtime/skills/<name>/` and runs host sync.
- [ ] **Local agent file:** `--source <file.md>` copies the file to `runtime/agents/<name>.md` and runs host sync (including Antigravity frontmatter rendering).
- [ ] **Repo / bundle with `skills/` and/or `agents/`:** `--source <git-url-or-dir>` containing `skills/` and/or `agents/` copies each flat skill dir into `runtime/skills/` and each flat agent `.md` into `runtime/agents/`, then runs host sync.
- [ ] **Git URL source:** Clones remote/local git URL to a temporary directory, installs into `runtime/`, cleans up temp dir, and runs host sync.
- [ ] **Explicit `--name` and `--type`:** Respects `--name <name>` and `--type skill|agent` when provided, without extra content validation (trusts the user).
- [ ] **Overwrite by default:** Reinstalling an existing skill or agent in `runtime/` replaces it cleanly and re-syncs hosts (`ok`, `0`).
- [ ] **Missing/unreachable source:** Missing local path or failed git clone returns lean `error` (`1`) without mutating `runtime/`.

---

## 5. `create` — Worktree Creation (`tests/test_create_worktree.py`)

- [ ] **Standard worktree creation:** `--project <name> --slug <slug>` creates `worktrees/<project>-<slug>` on `<type>/<slug>` (default `feature/<slug>`) from `<default_branch>` and updates `lagann.code-workspace`.
- [ ] **Flexible `--type` & `--branch`:** Accepts any `--type <prefix>` string (default `feature`) or `--branch <custom>` override; lets `git` validate ref names and reject already-existing/checked-out branches (surfaced as lean `error`, `1`).
- [ ] **Base checkout pull:** Switches `projects/<name>` to `<default_branch>` and pulls before branching. Pull failure emits a warning in JSON output and still creates the worktree (`ok`, `0`); `--skip-pull` skips pulling.
- [ ] **Whitelisted config copy:** Expands `copy` globs (e.g., `**/.env`, `**/.env.*`, at any depth) from `projects/<name>` into the new worktree; emits warnings for patterns matching no files without failing. Never overwrites files git already checked out. Never copies or symlinks `node_modules`.
- [ ] **`post_create` execution:** Runs configured `post_create` commands inside the new worktree. On failure, returns lean `error` (`1`) and leaves `worktrees/<project>-<slug>` in place for inspection.
- [ ] **Safety & path checks:** Returns lean `error` (`1`) on unknown `--project`, path-unsafe `--slug` (empty, `.`, `..`, `/`, `\`, whitespace), or already-existing `worktrees/<project>-<slug>`.

---

## 6. `ship` — Resumable Merge, Push & Teardown (`tests/test_ship_worktree.py`)

- [ ] **Worktree & owner resolution:** Accepts worktree folder name (`<project>-<slug>`) or path, resolves relative to Lagann root, and identifies owning project via `git rev-parse --git-common-dir` (handles hyphenated project names).
- [ ] **Safety refusals:** Refuses shipping `<default_branch>`, `main`, `master`, paths outside `worktrees/`, or unregistered repos (lean `error`, `1`).
- [ ] **Happy path (clean worktree):** Fetches `<remote>`, merges `<remote>/<base>` into worktree, pushes feature branch, verifies/checks out `<base>` in base checkout, `merge --ff-only <remote>/<base>`, `merge --no-ff <feature>`, pushes `<base>`, removes worktree, prunes, deletes local feature branch (keeps remote feature branch), and regenerates `lagann.code-workspace`. Returns `ok` (`0`).
- [ ] **Dirty worktree:** Without `--message`, pauses with `status: "uncommitted"`, exit `2`, and dirty file list. With `--message`, stages and commits changes, then completes shipping (`ok`, `0`).
- [ ] **Dirty base checkout:** If `projects/<name>` has uncommitted changes and no `MERGE_HEAD`, pauses with `status: "uncommitted"`, exit `2`, and dirty file list without modifying the base checkout.
- [ ] **Conflict pause & resume (worktree and base checkout):** Uses one shared merge-state check/resume helper for both repos. A merge conflict leaves conflict markers intact and exits `2` (`status: "conflict"` + conflicted file list). Re-running `ship` while unmerged exits `2`; re-running after resolving (staged `MERGE_HEAD` or already committed) commits if needed and finishes shipping (`ok`, `0`).
- [ ] **Idempotent re-run:** Re-running `ship` after partial completion (e.g., feature branch already pushed or merged) relies on git's natural idempotency and completes teardown cleanly (`ok`, `0`).

---

## 7. `destroy` — Idempotent Teardown (`tests/test_destroy_worktree.py`)

- [ ] **Full teardown:** Resolves worktree under `worktrees/`, deletes `<remote>/<branch>` (if present), removes worktree (`--force`), prunes, deletes local branch (`-D`), and regenerates `lagann.code-workspace` (`ok`, `0`).
- [ ] **`--keep-remote` (PR-gated flow):** Removes worktree and local branch and updates `lagann.code-workspace`, leaving `<remote>/<branch>` intact (`ok`, `0`).
- [ ] **Remote branch absent:** Succeeds cleanly (`ok`, `0`) when the feature branch was never pushed or was already deleted on `<remote>`.
- [ ] **Not found:** If `worktrees/<name>` does not exist, returns lean `error` (`1`, "not found").
- [ ] **Safety refusals:** Refuses deleting `projects/<name>`, `.`, or any path outside `worktrees/`, and refuses `<default_branch>`, `main`, or `master` (lean `error`, `1`).

---

## 8. `list` — Registry & Worktree Discovery (`tests/test_list.py`)

- [ ] **Empty / uninitialized workspace:** Returns `ok` (`0`) with `projects: []` and `worktrees: []` even when `lagann-workspace.json` or `worktrees/` does not exist yet.
- [ ] **Populated workspace:** Lists all registered `projects` (`name`, relative `path`, `default_branch`) and active `worktrees` under `worktrees/` (`name`, relative `path`, owning `project`, `branch`).
- [ ] **Hyphenated project names:** Correctly attributes worktrees like `worktrees/my-cool-app-fix-login` to project `my-cool-app` via `git worktree list`, not string splitting.
- [ ] **Filters non-worktree entries:** Excludes base checkouts under `projects/` and ignores stray non-git folders under `worktrees/`.
