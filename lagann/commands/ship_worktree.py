"""`ship` command: resumable merge, push, and teardown for a worktree."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lagann import LagannError, LagannPause
from lagann.git_ops import (
    check_or_resume_merge,
    current_branch,
    dirty_files,
    run_git,
    unmerged_files,
)
from lagann.registry import (
    ensure_inside_worktrees,
    find_owning_project,
    load_registry,
    resolve_worktree_path,
)
from lagann.workspace import regenerate_workspace

PROTECTED_BRANCHES = {"main", "master"}


def _merge_or_pause(cwd: Path, args: list[str], label: str) -> None:
    res = run_git(["merge", *args], cwd=cwd, check=False)
    if res.returncode != 0:
        conflicts = unmerged_files(cwd)
        if conflicts:
            raise LagannPause(
                "conflict",
                {
                    "repo": label,
                    "files": conflicts,
                    "message": f"Merge conflict in {label}; resolve conflicts and re-run ship",
                },
            )
        detail = (res.stderr or res.stdout).strip().splitlines()
        msg = detail[-1] if detail else f"git merge {' '.join(args)} failed"
        raise LagannError(msg)


def run(root: Path, worktree: str, message: str | None = None) -> dict[str, Any]:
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
        raise LagannError(f"Refusing to ship protected/default branch: {branch}")

    # Step 1: resume pending merge or handle dirty state in worktree
    check_or_resume_merge(wt_path, wt_path.name)
    wt_dirty = dirty_files(wt_path)
    if wt_dirty:
        if not message:
            raise LagannPause(
                "uncommitted",
                {
                    "repo": wt_path.name,
                    "files": wt_dirty,
                    "message": f"Uncommitted changes in {wt_path.name}; pass --message to commit",
                },
            )
        run_git(["add", "-A"], cwd=wt_path)
        run_git(["commit", "-m", message], cwd=wt_path)

    # Step 2: fetch & merge <remote>/<base> into worktree
    run_git(["fetch", remote], cwd=wt_path)
    _merge_or_pause(wt_path, ["--no-edit", f"{remote}/{default_branch}"], wt_path.name)

    # Step 3: push feature branch
    run_git(["push", "-u", remote, branch], cwd=wt_path)

    # Step 4: merge feature branch into base checkout & push
    resumed_base = check_or_resume_merge(base_dir, proj_name)
    if not resumed_base:
        base_dirty = dirty_files(base_dir)
        if base_dirty:
            raise LagannPause(
                "uncommitted",
                {
                    "repo": proj_name,
                    "files": base_dirty,
                    "message": f"Uncommitted changes in base checkout {proj_name}",
                },
            )
        if current_branch(base_dir) != default_branch:
            run_git(["checkout", default_branch], cwd=base_dir)
        run_git(["fetch", remote], cwd=base_dir)
        run_git(["merge", "--ff-only", f"{remote}/{default_branch}"], cwd=base_dir)
        _merge_or_pause(base_dir, ["--no-ff", "--no-edit", branch], proj_name)

    run_git(["push", remote, default_branch], cwd=base_dir)

    # Step 5: tear down worktree & local feature branch (keep remote)
    if wt_path.exists():
        run_git(["worktree", "remove", str(wt_path)], cwd=base_dir)
    run_git(["worktree", "prune"], cwd=base_dir)
    run_git(["branch", "-d", branch], cwd=base_dir, check=False)
    regenerate_workspace(root)

    return {
        "project": proj_name,
        "worktree": wt_path.name,
        "branch": branch,
        "default_branch": default_branch,
    }
