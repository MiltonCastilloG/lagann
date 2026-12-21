"""`destroy` command: remove worktree and local/remote branches."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lagann import LagannError
from lagann.git_ops import current_branch, remote_branch_exists, run_git
from lagann.registry import (
    ensure_inside_worktrees,
    find_owning_project,
    load_registry,
    resolve_worktree_path,
)
from lagann.workspace import regenerate_workspace

PROTECTED_BRANCHES = {"main", "master"}


def run(root: Path, worktree: str, keep_remote: bool = False) -> dict[str, Any]:
    wt_path = ensure_inside_worktrees(root, resolve_worktree_path(root, worktree))
    if not wt_path.exists():
        raise LagannError(f"Worktree not found: {worktree}")

    registry = load_registry(root)
    proj_name, proj = find_owning_project(root, wt_path, registry)
    base_dir = (root / proj["path"]).resolve()
    default_branch = proj["default_branch"]
    remote = proj.get("remote", "origin")

    branch = current_branch(wt_path)
    if branch in PROTECTED_BRANCHES or branch == default_branch:
        raise LagannError(f"Refusing to destroy protected/default branch: {branch}")

    deleted_remote = False
    if not keep_remote and branch != "HEAD":
        if remote_branch_exists(base_dir, remote, branch):
            run_git(["push", remote, "--delete", branch], cwd=base_dir)
            deleted_remote = True

    run_git(["worktree", "remove", "--force", str(wt_path)], cwd=base_dir)
    run_git(["worktree", "prune"], cwd=base_dir)
    if branch != "HEAD":
        run_git(["branch", "-D", branch], cwd=base_dir, check=False)

    regenerate_workspace(root)
    return {
        "project": proj_name,
        "worktree": wt_path.name,
        "branch": branch,
        "deleted_remote": deleted_remote,
    }
